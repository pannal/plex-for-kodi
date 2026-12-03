# coding=utf-8

EAC3JOC_CONST = 7594878993
EAC3JOC_STR = ("".join(list(chr(int(a)-10) for a in [str(EAC3JOC_CONST)[i:i + 2]
                                                     for i in range(0, len(str(EAC3JOC_CONST)), 2)]))).lower()


class AudioCodecMixin(object):
    """
    Properly display JOC and DTS variants using Plex stream profiles.
    Modern Plex Media Server exposes JOC/object-based Dolby profiles in stream.profile
    (e.g., "dolby digital plus + dolby atmos", "dolby truehd + dolby atmos") alongside DTS profiles.

    This mixin can be used in a MediaItem as well as a PlexStream-like object
    """

    def translateAudioCodec(self, codec=None):
        mc = getattr(self, "mediaChoice")
        streamBase = mc.audioStream if mc else self
        if not any([codec, hasattr(streamBase, "codec")]):
            return ''

        codec = (codec or (streamBase.codec or '')).lower()
        title = streamBase.title.lower()
        profile = (getattr(streamBase, "profile", "") or "").lower()

        if codec == "dca-ma" or (codec == "dca" and streamBase.profile == "ma"):
            codec = "DTS-HD MA"
            if "dts-x" in title or "dts:x" in title or "dtsx" in title:
                codec = "DTS:X"
        elif codec == "dts-hd" or (codec == "dca" and streamBase.profile == "hd"):
            codec = "DTS-HD"
        elif codec == "dts-es" or (codec == "dca" and streamBase.profile == "es"):
            codec = "DTS-ES"
        elif codec == "dts-hra" or (codec == "dca" and streamBase.profile == "hra"):
            codec = "DTS-HRA"
        elif codec == 'dca':
            codec = "DTS"
        elif codec == "truehd":
            codec = "TrueHD"
            if EAC3JOC_STR in profile:
                codec = "TrueHD {}".format(EAC3JOC_STR.capitalize())
            return codec
        elif codec == "eac3":
            if EAC3JOC_STR in profile:
                return "DD+ {}".format(EAC3JOC_STR.capitalize())

        return codec.upper()
