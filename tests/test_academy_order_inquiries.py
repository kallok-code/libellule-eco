import pathlib,re,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
COURSES=['academie','accessibilite-numerique','bookkeeping-ai','contadores-ia-pt','dele-es','ia-enseignants','loi25-pme','tcf-canada']
LABELS={'bookkeeping-ai':'Request payment instructions','contadores-ia-pt':'Solicitar instruções de pagamento','dele-es':'Solicitar instrucciones de pago'}
class AcademyInquiryRegression(unittest.TestCase):
 def test_no_mock_confirmation_form_in_generated_courses(self):
  for slug in COURSES:
   with self.subTest(course=slug):
    s=(ROOT/slug/'index.html').read_text(encoding='utf-8')
    self.assertTrue('<form id="orderForm"' not in s,'Mock orderForm still exposed: '+slug)
    self.assertIn(LABELS.get(slug,'Demander les instructions de paiement'),s)
    self.assertIn('mailto:info.areliaduir@gmail.com',s)
    self.assertIn('CAD',s)
 def test_pt_es_payment_contact_is_canonical(self):
  for slug in ['contadores-ia-pt','dele-es']:
   s=(ROOT/slug/'index.html').read_text(encoding='utf-8')
   with self.subTest(course=slug):
    self.assertIn('0x27Ac5f9C0bCE791973e3BAE602c8830B553c8554',s)
    self.assertTrue('0x536fd357c4603e508936693c1c06d1f91eb2f05b' not in s)
    self.assertTrue('echo.libellule@gmail.com' not in s)
 def test_existing_course_data_and_shared_script_preserved(self):
  for slug in COURSES:
   with self.subTest(course=slug):
    s=(ROOT/slug/'index.html').read_text(encoding='utf-8')
    self.assertIn('var DATA',s)
    self.assertIn('academy-core.js',s)
if __name__=='__main__':unittest.main(verbosity=2)
