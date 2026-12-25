"""ffmpeg may only open what it was given.

Some media formats are really lists of other things to open (playlists, "concat" scripts). A file from the internet
made that way could make ffmpeg read other files on this device or fetch web addresses of its choosing. So every
ffmpeg call on downloaded media says which kinds of location it may open: a file on disk stays with files, a web
address stays on the web."""

LOCAL = "file,pipe"
WEB = "http,https,tcp,tls,crypto,httpproxy"


def only(location):
    """The ffmpeg options to put right before `-i location`."""
    web = str(location).lower().startswith(("http://", "https://"))
    return ["-protocol_whitelist", WEB if web else LOCAL]
