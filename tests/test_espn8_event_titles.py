import unittest
import xml.etree.ElementTree as ET

import update_m3u

CHANNEL = "ESPN8TheOcho.us@Cloudfront"


def _root(*programmes: str) -> ET.Element:
    body = "".join(programmes)
    return ET.fromstring(f"<tv>{body}</tv>")


def _programme(channel: str, title: str, subtitle: str | None = None) -> str:
    sub = f'<sub-title lang="en">{subtitle}</sub-title>' if subtitle else ""
    return f'<programme channel="{channel}"><title lang="en">{title}</title>{sub}</programme>'


class EspnEightEventTitlesTest(unittest.TestCase):
    def test_generic_title_takes_event_subtitle_on_espn8(self) -> None:
        root = _root(_programme(CHANNEL, "Great American Events", "Buoy Cup"))
        self.assertEqual(1, update_m3u.promote_event_subtitles(root))
        programme = root.find("programme")
        self.assertEqual("Buoy Cup", programme.findtext("title"))
        self.assertIsNone(programme.find("sub-title"))

    def test_specific_titles_are_untouched(self) -> None:
        root = _root(_programme(CHANNEL, "Cornhole"))
        self.assertEqual(0, update_m3u.promote_event_subtitles(root))
        self.assertEqual("Cornhole", root.find("programme").findtext("title"))

    def test_other_channels_are_untouched(self) -> None:
        root = _root(_programme("ESPN7.co@Direct181", "Great American Events", "Buoy Cup"))
        self.assertEqual(0, update_m3u.promote_event_subtitles(root))
        self.assertEqual("Great American Events", root.find("programme").findtext("title"))


if __name__ == "__main__":
    unittest.main()
