import unittest
from docarchwizard.theme import THEMES, appearance

class ThemeTests(unittest.TestCase):
    def test_full_palettes(self):
        names=('Midnight Indigo','Ocean Blue','Forest Emerald','Light Platinum')
        for key in ('bg','panel','ink','edge','top','bottom'):
            self.assertEqual(len({getattr(THEMES[n],key) for n in names}),4)
    def test_accent_override_preserves_surfaces(self):
        before=appearance('Forest Emerald'); after=appearance('Forest Emerald','Indigo')
        self.assertEqual(before.bg,after.bg); self.assertEqual(before.panel,after.panel)
        self.assertNotEqual(before.accent,after.accent)
    def test_legacy_and_unknown(self):
        self.assertEqual(appearance('Dark','Teal').panel,'#1b293d')
        self.assertEqual(appearance('invalid','invalid'),THEMES['Light'])
    def test_text_contrast(self):
        def lum(hex):
            rgb=[int(hex[i:i+2],16)/255 for i in (1,3,5)]
            return sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for w,v in zip((.2126,.7152,.0722),rgb))
        for t in THEMES.values():
            for bg in (t.bg,t.panel,t.top,t.bottom):
                a,b=sorted((lum(t.ink),lum(bg))); self.assertGreaterEqual((b+.05)/(a+.05),4.5)
