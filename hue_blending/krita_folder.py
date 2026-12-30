from krita import Krita


def resource_folder():
    """Where Krita keeps the user's brushes."""
    return Krita.instance().readSetting("", "ResourceDirectory", "") or Krita.instance().getAppDataLocation()
