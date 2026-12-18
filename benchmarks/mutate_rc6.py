"""Exercise one isolated fault per assertion. No providers."""
from mutate_rc3 import run

TRUST='test_rc6_trust.Trust.test_'
IO='test_rc6_io.IO.test_'
DISK='test_rc6_storage.Disk.test_'

FAULTS=[
 ('mission','owners=inherited.get("owners",set())','owners=set()',TRUST+'owner_0'),
 ('mission','r.strip().casefold() for r in active','r.strip() for r in active',TRUST+'owner_1'),
 ('mission','add(plan["owner"].strip().casefold())','add(plan["owner"].strip())',TRUST+'owner_6'),
 ('native_events',"not ends,'Claude","True,'Claude",TRUST+'cc_2'),
 ('native_events',"not ends,'Codex","True,'Codex",TRUST+'codex_3'),
 ('native_events',"not ends,'Gemini","True,'Gemini",TRUST+'gemini_2'),
 ('native_events',"('running','pending_init')","('running','pending_init','unknown')",TRUST+'codex_8'),
 ('execution','sha((Path(tmp)/name).read_bytes())==sha(raw)','True',DISK+'tamper_0'),
 ('execution','files.items():\n            need(sha','[(k,v) for k,v in files.items() if k!=entry]:\n            need(sha',DISK+'tamper_1'),
 ('execution',"""v.encode('utf8') for k,v""","""v.rstrip().encode('utf8') for k,v""",IO+'bytes_case_0'),
 ('execution',"""v.encode('utf8') for k,v""","""v.replace(chr(13),'').encode('utf8') for k,v""",IO+'bytes_case_1'),
 ('execution',"""v.encode('utf8') for k,v""","""v.encode('utf8','ignore').lstrip(bytes.fromhex('efbbbf')) for k,v""",IO+'bytes_case_7'),
 ('preferences','json.dumps(explicit,indent=2)','json.dumps(c,indent=2)',IO+'pref_0'),
 ('preferences',"and load(profile).get('cost_display')=='off'","and False",IO+'pref_3'),
 ('evidence','Fraction(Decimal(str(n)))','float(n)',IO+'delta_0'),
 ('evidence','Fraction(Decimal(str(n)))','Decimal(str(n))',IO+'delta_6'),
 ('regression',"not path.with_suffix('.lock').exists()","True",DISK+'index_0'),
 ('regression',"path.with_suffix('.writer')","path.with_suffix('.other')",DISK+'index_1'),
 ('storage','if not readonly:', 'if False:',DISK+'lock_0'),
 ('storage','if os.path.exists(name):','if False:',DISK+'retry_6')
]

if __name__=='__main__':
    run(FAULTS)
