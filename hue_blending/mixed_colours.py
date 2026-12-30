"""How two colours mix, for the graphics card. There are two ways to choose from.

Paint: a blend goes in a straight line from one colour to the other, so it is even all the way, and opposite colours
meet in brown or grey. It bends only where paint does: yellow and blue bend towards green, red and blue to purple.

Prismatic: a blend goes round the painter's wheel, where yellow is as far from blue as from red, and passes the hues
in between like a rainbow. Only colours that lie opposite each other turn dull.

In both, how light a mix is goes by how the colours look in black and white, so it never gets darker or lighter than
what it comes from.

Each has take_apart, which turns a colour into six numbers that can be averaged, and put_together, which turns the
average back. The first number is how light the colour looks, squared for slightly lighter mixes.
"""

SHARED = """
vec3 linear(vec3 c) { return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c)); }
vec3 screen(vec3 c) {
    c = clamp(c, 0.0, 1.0);
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}

// Oklab: x is how light, y and z the hue and how vivid
vec3 to_lab(vec3 c) {
    c = linear(c);
    vec3 l = vec3(dot(c, vec3(0.4122214708, 0.5363325363, 0.0514459929)),
                  dot(c, vec3(0.2119034982, 0.6806995451, 0.1073969566)),
                  dot(c, vec3(0.0883024619, 0.2817188376, 0.6299787005)));
    l = pow(max(l, 0.0), vec3(1.0 / 3.0));
    return vec3(dot(l, vec3(0.2104542553, 0.7936177850, -0.0040720468)),
                dot(l, vec3(1.9779984951, -2.4285922050, 0.4505937099)),
                dot(l, vec3(0.0259040371, 0.7827717662, -0.8086757660)));
}
vec3 lab_to_linear(vec3 o) {
    vec3 l = vec3(o.x + 0.3963377774 * o.y + 0.2158037573 * o.z,
                  o.x - 0.1055613458 * o.y - 0.0638541728 * o.z,
                  o.x - 0.0894841775 * o.y - 1.2914855480 * o.z);
    l = l * l * l;
    return vec3(dot(l, vec3(4.0767416621, -3.3077115913, 0.2309699292)),
                dot(l, vec3(-1.2684380046, 2.6097574011, -0.3413193965)),
                dot(l, vec3(-0.0041960863, -0.7034186147, 1.7076147010)));
}
bool fits(vec3 c) { return all(greaterThan(c, vec3(-0.002))) && all(lessThan(c, vec3(1.002))); }

// How light a colour looks in black and white, from 0 to 1 in steps that look even
float grey(vec3 c) { return pow(max(dot(c, vec3(0.2126, 0.7152, 0.0722)), 0.0), 1.0 / 3.0); }
// The most vivid a hue can be on a screen when it is that light
float most(float light, vec2 way) {
    float low = 0.0, high = 0.4;
    for (int i = 0; i < 10; i++) {
        float middle = (low + high) * 0.5;
        if (fits(lab_to_linear(vec3(light, middle * way)))) low = middle; else high = middle;
    }
    return low;
}
"""

PAINT = SHARED + """
const vec2 TO_GREEN = vec2(-0.094, 0.149), TO_BLUE = vec2(0.208, 0.028), TO_PURPLE = vec2(0.045, -0.035);

// How close a hue is to the one in the middle, 1 to 0, both in degrees
float near(float hue, float middle, float reach) {
    float away = min(abs(mod(hue - middle + 180.0, 360.0) - 180.0) / reach, 1.0);
    return (1.0 - away * away) * (1.0 - away * away);
}
void take_apart(vec3 rgb, out vec3 paint, out vec3 primaries) {
    vec2 place = to_lab(rgb).yz;
    float strong = length(place), hue = strong > 0.0001 ? degrees(atan(place.y, place.x)) : 0.0;
    float light = grey(linear(rgb));
    paint = vec3(light * light, place);
    primaries = strong * vec3(near(hue, 20.0, 42.0) / 0.22, near(hue, 100.0, 62.0) / 0.17,
                              near(hue, 250.0, 55.0) / 0.30);
}
// How far a mix of two primaries bends: not for one alone, most for as much of each, and gently in between
float bend(float one, float other, float gently) {
    float both = max(one + other, 0.0001), even = 4.0 * max(one * other, 0.0) / (both * both);
    return both * pow(even, gently);
}
vec3 put_together(vec3 paint, vec3 primaries) {
    float green = bend(primaries.y, primaries.z, 1.17), purple = bend(primaries.x, primaries.z, 1.5);
    // With only a little yellow left the bend ends early. Without this the last step to blue is a sudden one: a line
    float bluer = max(primaries.z - primaries.y, 0.0) / max(primaries.y + primaries.z, 0.0001);
    float last = bend(primaries.y, primaries.z, 1.5) * pow(bluer, 3.6);
    vec2 place = paint.yz + green * TO_GREEN + last * TO_BLUE + purple * TO_PURPLE;
    float wanted = length(place), target = sqrt(max(paint.x, 0.0)), light = target, strong;
    vec2 way = wanted > 0.0001 ? place / wanted : vec2(1.0, 0.0);
    // A mix nears the most a screen can show gently: stopping there at once would leave a line in the blend
    // A vivid colour looks lighter or darker than its number in Oklab says, so that number is found in a few steps
    float gently = smoothstep(0.0, 0.9, green + purple);
    vec3 made;
    for (int i = 0; i < 6; i++) {
        float limit = most(light, way), gentle = wanted / pow(1.0 + pow(wanted / max(limit, 0.0001), 4.0), 0.25);
        strong = mix(min(wanted, limit), gentle, gently);
        made = lab_to_linear(vec3(light, strong * way));
        light = clamp(light + target - grey(made), 0.0, 1.0);
    }
    return screen(made);
}
"""

PRISMATIC = SHARED + """
// Red, orange, yellow, green, sea green, teal, blue, purple and red again: their place on the painter's wheel, their
// hue in Oklab, and how vivid each is at its best
const int PLACES = 9;
const float WHEEL[PLACES] = float[PLACES](0.0, 60.0, 120.0, 180.0, 196.0, 208.0, 240.0, 300.0, 360.0);
const float HUE[PLACES] = float[PLACES](27.0, 60.0, 106.0, 139.0, 163.0, 205.0, 265.0, 325.0, 387.0);
const float BEST[PLACES] = float[PLACES](0.25, 0.19, 0.17, 0.20, 0.15, 0.16, 0.37, 0.27, 0.25);

float place_of(float hue) {
    hue = hue < HUE[0] ? hue + 360.0 : hue;
    for (int i = 1; i < PLACES; i++)
        if (hue <= HUE[i]) return mix(WHEEL[i - 1], WHEEL[i], (hue - HUE[i - 1]) / (HUE[i] - HUE[i - 1]));
    return 0.0;
}
vec2 hue_and_best(float place) {
    for (int i = 1; i < PLACES; i++)
        if (place <= WHEEL[i]) return mix(vec2(HUE[i - 1], BEST[i - 1]), vec2(HUE[i], BEST[i]),
                                          (place - WHEEL[i - 1]) / (WHEEL[i] - WHEEL[i - 1]));
    return vec2(HUE[0], BEST[0]);
}
float turn(vec2 v) { float a = degrees(atan(v.y, v.x)); return a < 0.0 ? a + 360.0 : a; }

void take_apart(vec3 rgb, out vec3 paint, out vec3 more) {
    vec3 lab = to_lab(rgb);
    float strong = length(lab.yz), place = strong > 0.0001 ? place_of(turn(lab.yz)) : 0.0;
    float vivid = strong / hue_and_best(place).y;
    more = vec3(vivid, 0.0, 0.0);
    float light = grey(linear(rgb));
    paint = vec3(light * light, vivid * vec2(cos(radians(place)), sin(radians(place))));
}
// How much of one hue a mix of two of red, yellow and blue still is at that place. With less, the third one is in it
float of_two(float place) {
    float edge = 0.5 / cos(radians(mod(place, 120.0) - 60.0));
    float corner = mix(0.88, 0.75, smoothstep(10.0, 40.0, abs(place - 240.0)));     // rounded, for a gentle change
    return edge / pow(1.0 + pow(edge / corner, 12.0), 1.0 / 12.0);
}
vec3 put_together(vec3 paint, vec3 more) {
    float vivid = more.x;
    float one = vivid > 0.0001 ? min(length(paint.yz) / vivid, 1.0) : 1.0;      // 1: all of one hue, 0: opposites
    float apart = 1.0 - one;
    vec2 hue = length(paint.yz) > 0.0001 ? normalize(paint.yz) : vec2(0.0);
    // All three of red, yellow and blue make a dull brown. Without this red and teal would pass through blue
    float close = smoothstep(0.36, 0.95, one / of_two(turn(hue)));
    vec2 seen = close * (1.0 - pow(apart, 2.8)) * hue + 0.18 * (1.0 - close) * vec2(0.5, 0.866);
    float place = turn(seen), soon = 0.25;
    vec2 best = hue_and_best(place);
    // The table hurries through teal. A mix such as yellow and blue stays green for longer and then goes evenly to blue
    if (place > 180.0 && place < 240.0) {
        float far = smoothstep(0.0, 1.0, pow((place - 180.0) / 60.0, 1.6));
        best = mix(best, mix(hue_and_best(180.0), hue_and_best(240.0), far), smoothstep(0.0, 0.4, apart));
        soon = mix(0.25, 0.12, far);
    }
    float wanted = vivid * length(seen) * best.y, target = sqrt(max(paint.x, 0.0)), light = target, strong;
    vec2 way = vec2(cos(radians(best.x)), sin(radians(best.x)));
    // A mix nears the most a screen can show gently: stopping there at once would leave a line in the blend
    // A vivid colour looks lighter or darker than its number in Oklab says, so that number is found in a few steps
    float gently = smoothstep(0.0, soon, apart);
    vec3 made;
    for (int i = 0; i < 6; i++) {
        float limit = most(light, way), gentle = wanted / pow(1.0 + pow(wanted / max(limit, 0.0001), 4.0), 0.25);
        strong = mix(min(wanted, limit), gentle, gently);
        made = lab_to_linear(vec3(light, strong * way));
        light = clamp(light + target - grey(made), 0.0, 1.0);
    }
    return screen(made);
}
"""

STYLES = {"Paint": PAINT, "Prismatic": PRISMATIC}
