"""camkit: fake IP cameras for testing AUREX HR PRO's camera feature without real hardware.

HTTP fakes (stdlib only + Pillow): FakeHikvision, FakeDahua, FakeProvision, FakeMjpeg.
RTSP fake (needs the ffmpeg binary with libx264): FakeRtsp.
pytest fixtures: camkit.fixtures (fake_hik, fake_dahua, fake_provision, fake_mjpeg, fake_rtsp).
See README.md in this folder.
"""
from .http_cams import (DEFAULT_PASSWORD, DEFAULT_USER, FakeDahua, FakeHikvision, FakeHttpCamera,  # noqa: F401
                        FakeMjpeg, FakeProvision)
from .frames import make_jpeg  # noqa: F401
from .rtsp import FakeRtsp, rtsp_available  # noqa: F401

__all__ = ["FakeHttpCamera", "FakeHikvision", "FakeDahua", "FakeProvision", "FakeMjpeg", "FakeRtsp",
           "rtsp_available", "make_jpeg", "DEFAULT_USER", "DEFAULT_PASSWORD"]
