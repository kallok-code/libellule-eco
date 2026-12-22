import pathlib,re,unittest,sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
class TcfEntryRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.source=(ROOT/'tcf-canada/index.html').read_text(encoding='utf-8')
    def test_featured_cta_targets_tcf_course(self):
        match=re.search(r'<a class="btn btn-ghost" href="([^"]+)">Voir le parcours vedette</a>',self.source)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1),'#/formation/tcf-canada')
    def test_home_copy_matches_tcf_not_life_coaching(self):
        for phrase in ['pour lire sa vie','retraite sacrée','La clarté s','7 clés','Clarté intérieure']:
            with self.subTest(phrase=phrase):self.assertNotIn(phrase,self.source)
    def test_checkout_has_no_mock_enrollment_form(self):
        self.assertNotIn('<form id="orderForm"',self.source)
        self.assertIn('Demander les instructions de paiement',self.source)
        self.assertIn('info.areliaduir@gmail.com',self.source)
        self.assertIn('CAD',self.source)
    def test_course_and_shared_academy_script_preserved(self):
        self.assertIn('TCF Canada — Réussir les 4 épreuves',self.source)
        self.assertIn('academy-core.js',self.source)
        self.assertIn('Ajouter au panier',self.source)
if __name__=='__main__':unittest.main(verbosity=2)
