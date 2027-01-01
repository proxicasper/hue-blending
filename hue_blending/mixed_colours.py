"""How two colours mix, for the graphics card. There are two ways to choose from.

Paint: a blend goes in a straight line from one colour to the other, so it is even all the way, and opposite colours
meet in brown or grey. It bends only where paint does: yellow and blue go through green and teal, red and blue
through purple, and purple and yellow through red and orange. And as with paint, a dark colour overpowers a light one:
a little blue turns a lot of yellow green.

Prismatic: a blend goes round the painter's wheel, where yellow is as far from blue as from red, and passes the hues
in between like a rainbow. Only colours that lie opposite each other turn dull.

In both, how light a mix is goes by how the colours look in black and white. It never gets darker than the darkest colour
it comes from.

Each has take_apart, which turns a colour into nine numbers that can be averaged, strength, which tells how much it
counts in that average, and put_together, which turns the average back.
"""

SHARED = """
vec3 linear(vec3 c) { return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c)); }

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
"""

PAINT = SHARED + """
// Where a mix of two hues bends to, as red minus green and as blue minus the two
const vec2 TO_PURPLE = vec2(-0.119, 0.376), TO_ORANGE = vec2(0.257, -0.152), TO_SKY = vec2(-0.332, 0.487);
// Yellow and blue go through green, teal and a clean deep blue. Blue hardly changes with a little yellow in it, and then
// gets lighter as it turns to teal: another hue that is as dark as before would look cloudy. This is how far red, green
// and blue are from a straight line, for more and more yellow
const int STEPS = 5;
const vec3 TO_GREEN[STEPS] = vec3[STEPS](
    vec3(-1.021, 0.990, 0.363),
    vec3(1.877, 4.376, 1.218),
    vec3(-28.704, -19.175, -17.278),
    vec3(67.244, 27.539, 26.556),
    vec3(-40.232, -12.977, -11.355));
// Where on that way a hue is: the hue, how much of it is yellow, and how vivid it is there
const int STOPS = 14;
const vec3 WAY[STOPS] = vec3[STOPS](
    vec3(105.0, 0.989, 0.176),
    vec3(115.0, 0.856, 0.184),
    vec3(125.0, 0.746, 0.194),
    vec3(135.0, 0.660, 0.203),
    vec3(145.0, 0.566, 0.202),
    vec3(160.0, 0.448, 0.163),
    vec3(175.0, 0.388, 0.136),
    vec3(190.0, 0.348, 0.123),
    vec3(205.0, 0.316, 0.120),
    vec3(220.0, 0.284, 0.125),
    vec3(235.0, 0.247, 0.142),
    vec3(245.0, 0.215, 0.163),
    vec3(255.0, 0.167, 0.200),
    vec3(262.0, 0.108, 0.249));

// How much a dark colour overpowers a light one. 0: not at all
const float STRENGTH = 2.5;

// How close a hue is to the one in the middle, 1 to 0, both in degrees
float near(float hue, float middle, float reach) {
    float away = min(abs(mod(hue - middle + 180.0, 360.0) - 180.0) / reach, 1.0);
    return (1.0 - away * away) * (1.0 - away * away);
}
// How light a colour is in an art app's black and white
float light(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }

// How bright it really is. A vivid blue looks brighter than the number above says
float bright(vec3 c) {
    float shines = dot(linear(c), vec3(0.2126, 0.7152, 0.0722));
    return shines <= 0.0031308 ? 12.92 * shines : 1.055 * pow(shines, 1.0 / 2.4) - 0.055;
}
const float DARKEST = 0.1;      // what is darker than this counts as black

// What yellow and blue make of each other, on top of their straight mix
vec3 bend_to_green(float yellow, float blue) {
    float both = max(yellow + blue, 0.0001), part = yellow / both;
    vec3 off = vec3(0.0);
    for (int i = STEPS - 1; i >= 0; i--) off = off * part + TO_GREEN[i];
    return both * (1.0 - part) * part * off;
}
// Green and teal count as the yellow and blue they are made of. Or the next stroke would take a teal for a colour of its
// own, and yellow on it would turn grey
vec2 yellow_and_blue(float hue, float strong) {
    vec2 found = strong * vec2(near(hue, 98.0, 43.0) / 0.17, near(hue, 258.0, 46.0) / 0.30);
    for (int i = 1; i < STOPS; i++)
        if (hue > WAY[i - 1].x && hue <= WAY[i].x) {
            vec2 stop = mix(WAY[i - 1].yz, WAY[i].yz, (hue - WAY[i - 1].x) / (WAY[i].x - WAY[i - 1].x));
            float much = min(strong / stop.y, 1.2);
            found = much * smoothstep(0.2, 0.9, much) * vec2(stop.x, 1.0 - stop.x);
        }
    return found * smoothstep(0.03, 0.09, strong);
}
void take_apart(vec3 rgb, out vec3 paint, out vec4 hues, out float white, out float dark) {
    vec2 place = to_lab(rgb).yz;
    float strong = length(place), hue = strong > 0.0001 ? mod(degrees(atan(place.y, place.x)), 360.0) : 0.0;
    float pale = max(1.0 - strong / 0.03, 0.0);
    hues = vec4(strong * near(hue, 20.0, 42.0) / 0.22, yellow_and_blue(hue, strong),       // red, yellow, blue
                strong * near(hue, 318.0, 50.0) / 0.25);                                     // purple
    paint = rgb - bend_to_green(hues.y, hues.z);        // put_together adds it again
    white = pale * pale * light(rgb);
    dark = pow(0.3 / max(bright(rgb), DARKEST), 4.0);
}
// Painters call it tinting strength: blue counts about four times as much as yellow. Less so for greys, or black would
// take over
float strength(vec3 rgb) {
    float vivid = smoothstep(0.0, 0.18, length(to_lab(rgb).yz));
    return exp(STRENGTH * mix(0.4, 1.0, vivid) * (1.0 - light(rgb)));
}
// How far a mix of two hues bends: not for one alone, and most for as much of each
float bend(float one, float other) { return 4.0 * max(one * other, 0.0) / max(one + other, 0.0001); }

vec3 put_together(vec3 paint, vec4 hues, float white, float dark) {
    // Only yellow and blue that are not in a green bend with others
    float yellow = max(hues.y - 2.0 * hues.z, 0.0), blue = max(hues.z - 2.0 * hues.y, 0.0);
    float purple = bend(hues.x, blue), orange = bend(yellow, hues.w), sky = bend(blue, white);
    vec2 place = purple * TO_PURPLE + orange * TO_ORANGE + sky * TO_SKY;
    vec3 made = paint + bend_to_green(hues.y, hues.z);
    vec3 away = made + vec3(0.5 * place.x, -0.5 * place.x, place.y);
    float seen = clamp(light(made), 0.0, 1.0);
    away -= light(away);            // only the colour, so that the other bends leave a mix as light as it was
    // A mix nears the most a screen can show gently: stopping there at once would leave a line in the blend
    float gently = smoothstep(0.0, 0.5, purple + orange + sky);
    vec3 room = min((1.0 - seen) / max(away, 0.00001), seen / max(-away, 0.00001));
    float limit = min(room.x, min(room.y, room.z)), gentle = pow(1.0 + pow(max(limit, 0.001), -6.0), -1.0 / 6.0);
    vec3 mixed = clamp(seen + mix(min(1.0, limit), gentle, gently) * away, 0.0, 1.0);
    // Never darker than the darkest colour in it: the average of a high power is always above that, and close to it
    float least = 0.3 * pow(max(dark, 0.0001), -0.25), lift = max(least / max(bright(mixed), 0.001), 1.0);
    return min(mixed * mix(1.0, lift, smoothstep(DARKEST, 1.5 * DARKEST, least)), 1.0);
}
"""

PRISMATIC = SHARED + """
vec3 screen(vec3 c) {
    c = clamp(c, 0.0, 1.0);
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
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
bool fits(vec3 c, float slack) { return all(greaterThan(c, vec3(-slack))) && all(lessThan(c, vec3(1.002))); }

// How light a colour looks in black and white, from 0 to 1 in steps that look even
float grey(vec3 c) { return pow(max(dot(c, vec3(0.2126, 0.7152, 0.0722)), 0.0), 1.0 / 3.0); }
// The most vivid a hue can be on a screen when it is that light. slack: how far below nothing a colour's red, green and
// blue may go
float most(float light, vec2 way, float slack) {
    float low = 0.0, high = 0.4;
    for (int i = 0; i < 10; i++) {
        float middle = (low + high) * 0.5;
        if (fits(lab_to_linear(vec3(light, middle * way)), slack)) low = middle; else high = middle;
    }
    return low;
}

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

void take_apart(vec3 rgb, out vec3 paint, out vec4 more, out float white, out float dark) {
    vec3 lab = to_lab(rgb);
    float strong = length(lab.yz), place = strong > 0.0001 ? place_of(turn(lab.yz)) : 0.0;
    float vivid = strong / hue_and_best(place).y;
    more = vec4(vivid, 0.0, 0.0, 0.0);
    white = dark = 0.0;
    float light = grey(linear(rgb));        // squared, for slightly lighter mixes
    paint = vec3(light * light, vivid * vec2(cos(radians(place)), sin(radians(place))));
}
float strength(vec3 rgb) { return 1.0; }

// How much of one hue a mix of two of red, yellow and blue still is at that place. With less, the third one is in it
float of_two(float place) {
    float edge = 0.5 / cos(radians(mod(place, 120.0) - 60.0));
    float corner = mix(0.88, 0.75, smoothstep(10.0, 40.0, abs(place - 240.0)));     // rounded, for a gentle change
    return edge / pow(1.0 + pow(edge / corner, 12.0), 1.0 / 12.0);
}
vec3 put_together(vec3 paint, vec4 more, float white, float dark) {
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
        float limit = most(light, way, 0.002), gentle = wanted / pow(1.0 + pow(wanted / max(limit, 0.0001), 4.0), 0.25);
        strong = mix(min(wanted, limit), gentle, gently);
        made = lab_to_linear(vec3(light, strong * way));
        light = clamp(light + target - grey(made), 0.0, 1.0);
    }
    return screen(made);
}
"""

STYLES = {"Paint": PAINT, "Prismatic": PRISMATIC}
