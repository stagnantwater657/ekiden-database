import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from scale_roster_adapters import parse

class ScaleRosterTests(unittest.TestCase):
 def test_split_table_lines_and_labeled_marks(self):
  html='<div class="senshu"><h4>甲乙 太郎</h4><table><tr><td>出身校</td><td>甲高校</td></tr><tr><td>ベスト記録</td><td>3000mSC: 9:11.22<br>5000m: 14:50.17</td></tr></table></div>'
  row,=parse({'key':'chuo','grade':'1年生','url':'https://example.org'},html)
  self.assertEqual(row['fields']['high_school']['raw'],'甲高校')
  self.assertIn('other_3000msc',row['fields'])
  self.assertNotIn('3000m',row['fields'])
 def test_wix_like_staff_card_is_not_registered_in_aoyama(self):
  html='<div class="member-card"><div class="member-name">甲乙 太郎</div><div class="member-name-kana">あいう</div></div>'
  row,=parse({'key':'aoyama','url':'https://example.org'},html)
  self.assertEqual(row['role'],'staff_or_unconfirmed')
 def test_nodai_school_field_does_not_infer_birthplace(self):
  html='<table id="x" class="tablepress"><tr><td>氏名</td><td>甲乙 太郎<br>TEST Taro</td></tr><tr><td>出身校</td><td>甲高校(東京)</td></tr></table>'
  row,=parse({'key':'nodai','grade':'1年生','url':'https://example.org'},html)
  self.assertEqual(row['fields']['high_school']['raw'],'甲高校(東京)')
  self.assertNotIn('prefecture',row['fields'])
 def test_chuo_role_suffix_does_not_become_an_identity(self):
  html='<div class="senshu"><h4>甲乙 太郎【主将】</h4></div><div class="senshu"><h4>別人 次郎【副主務】</h4></div>'
  regular,held=parse({'key':'chuo','grade':'4年生','url':'https://example.org'},html)
  self.assertEqual(regular['name'],'甲乙 太郎')
  self.assertEqual(regular['rawName'],'甲乙 太郎【主将】')
  self.assertEqual(held['role'],'staff_or_unconfirmed')
if __name__=='__main__':unittest.main()
