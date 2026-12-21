"""Woven Boys & Toddler Boys 트렌드 분류 체계 (텍스트 기반 태깅).
상품명 · 설명 · 컬러명 · 소재 문자열로 판정한다. 이미지 판독은 아직 하지 않는다(Phase 2).
각 태그 = (차원, 태그명, 정규식). 정규식은 소문자 텍스트에 적용.
"""
import re

# 연령 · 성별 · 범위 ---------------------------------------------------------
GIRL = re.compile(r"\bgirls?\b|oldergirls|baby_girl|_girls_|\bniña|\bdress(es)?\b|\bskirts?\b|\bskort|\bblouse|\bleggings?\b|\btutu|\bruffle|\bcamisole|\bbikini|\btights\b|\bballerina|\bsequin|\bglitter|\btulle|\blace\b|\bpuff[- ]sleeve|\bsmock|\bbow\b|\bbows\b|\bunicorn|\bbutterfl|\bpeplum|\bbabydoll|\bheart print|\bfloral")
BOY = re.compile(r"\bboys?\b|olderboys|baby_boy|_boys_|\bniño|\bboy's|\bboys'")
EXCLUDE_CAT = {'Accessories', 'Shoes', 'Underwear', 'Sleepwear', 'Swim', 'Baby One-piece', 'Leggings', 'Dress & Skirt', 'Other'}

KNIT = re.compile(r"\bfleece|\bjersey|\bsweatshirt|\bsweatpant|\bhoodie|\bknit\b|\bknitted|\brib(bed)?\b|\bterry\b|\bsweater|\bcardigan|\bt-shirt|\btee\b|\bpolo\b|\bthermal|\bwaffle|\bvelour|\bpique|\bpiqué")
WOVEN_KW = re.compile(r"\bpoplin|\btwill|\bdenim|\bjeans?\b|\bcorduroy|\bcord\b|\bcanvas|\blinen|\boxford|\bchambray|\bripstop|\bflannel|\bseersucker|\bnylon|\bpuffer|\bpadded|\bquilted|\bparka|\bwindbreaker|\bshell\b|\btrench|\bwater[- ]repellent|\bchino|\bcargo|\bwoven|\bshirt\b|\bovershirt|\bshacket|\bblazer|\bsuit\b|\btrucker|\bbomber|\bvarsity jacket|\bcoach jacket|\bdungaree|\boveralls?|\bcrinkle|\btaffeta|\bherringbone|\btweed")
WOVEN_CAT = {'Shirt & Blouse', 'Denim', 'Outerwear', 'Pants & Shorts', 'Sets'}

# 디자인 요소 태그 -------------------------------------------------------------
TAGS = [
  # Category (woven boys 품목)
  ('Category', 'Button-up Shirt', r"\b(button[- ]?(up|down)|shirt with a (shirt|classic|camp|resort|cuban|mandarin|band) collar|oxford shirt|poplin shirt|flannel shirt|plaid shirt|check shirt|camp shirt|resort shirt|woven shirt)\b"),
  ('Category', 'Overshirt / Shacket', r"\bovershirt|\bshacket|\bshirt jacket"),
  ('Category', 'Cargo Pant', r"\bcargo (pant|trouser|jogger)|\bcargo\b(?!.*short)"),
  ('Category', 'Chino / Twill Pant', r"\bchino|\btwill (pant|trouser)|\bpleated (pant|trouser)|\btrousers?\b"),
  ('Category', 'Woven Jogger / Pull-on', r"\b(woven|poplin|twill|ripstop|nylon|tech|parachute) (jogger|pull-on|pants)|\bpull-on (pant|chino)|\bparachute"),
  ('Category', 'Jeans', r"\bjeans?\b"),
  ('Category', 'Shorts', r"\bshorts\b|\bbermuda"),
  ('Category', 'Puffer / Padded Jacket', r"\bpuffer|\bpadded|\bquilted jacket|\bdown jacket"),
  ('Category', 'Bomber / Varsity Jacket', r"\bbomber|\bvarsity jacket|\bletterman|\bcollege jacket"),
  ('Category', 'Trucker / Denim Jacket', r"\btrucker|\bdenim jacket|\bjean jacket"),
  ('Category', 'Rain / Shell Jacket', r"\brain(coat| jacket)|\bwindbreaker|\banorak|\bshell jacket|\bwater[- ]repellent|\bparka|\btrench"),
  ('Category', 'Vest / Gilet', r"\bvest\b|\bgilet|\bwaistcoat"),
  ('Category', 'Blazer / Suit', r"\bblazer|\bsuit\b|\bsuit (pant|jacket)|\btuxedo"),
  ('Category', 'Overall / Dungaree', r"\boveralls?|\bdungaree|\bshortall"),
  # Fabric
  ('Fabric', 'Denim', r"\bdenim|\bjeans?\b"),
  ('Fabric', 'Corduroy', r"\bcorduroy|\bcord\b|\bcords\b|\bwide[- ]wale|\bbabycord|\bneedlecord"),
  ('Fabric', 'Twill / Canvas', r"\btwill|\bcanvas|\bduck\b|\bgabardine|\bchino"),
  ('Fabric', 'Poplin / Oxford', r"\bpoplin|\boxford|\bbroadcloth"),
  ('Fabric', 'Flannel', r"\bflannel|\bbrushed (cotton|twill)"),
  ('Fabric', 'Linen / Linen-blend', r"\blinen"),
  ('Fabric', 'Ripstop / Nylon / Tech', r"\bripstop|\bnylon|\btechnical|\bparachute|\bcrinkle|\btaslan"),
  ('Fabric', 'Faux Shearling / Sherpa', r"\bshearling|\bsherpa|\bteddy|\bfaux fur|\bborg"),
  ('Fabric', 'Quilted / Padded', r"\bquilt|\bpadded|\bpuffer|\bdown\b"),
  ('Fabric', 'Chambray / Seersucker', r"\bchambray|\bseersucker"),
  ('Fabric', 'Herringbone / Tweed', r"\bherringbone|\btweed|\bwool[- ]blend|\bhrrngbn"),
  # Print / Pattern
  ('Print', 'Plaid / Check', r"\bplaid|\bcheck(ed|s)?\b|\btartan|\bgingham|\bbuffalo|\bgrid\b|\bwindowpane|\bhoundstooth|\bmadras"),
  ('Print', 'Stripe', r"\bstripe|\bstriped|\bpinstripe|\bticking"),
  ('Print', 'Camo', r"\bcamo|\bcamouflage"),
  ('Print', 'All-over Print', r"\ball[- ]?over|\bprinted (shirt|pant|short|jacket)|\bconversational|\btropical print|\bpalm print|\bfloral"),
  ('Print', 'Color Block', r"\bcolou?r[- ]?block|\bcontrast(ing)? (panel|color|colour)|\btwo[- ]tone|\bpanel(l)?ed"),
  ('Print', 'Washed / Faded', r"\bwashed|\bfaded|\bvintage wash|\bacid wash|\bgarment[- ]dyed|\bpigment|\bstone wash|\bsun[- ]?faded"),
  # Graphic
  ('Graphic', 'Licensed Character', r"\bdisney|\bmarvel|\bpixar|\bstar wars|\bpokémon|\bpokemon|\bminecraft|\bsimpsons|\bsonic|\bmario|\bnaruto|\bdragon ball|\bspider-?man|\bbatman|\bpaw patrol|\bbluey|\bmickey|\bsnoopy|\bpeanuts|\bharry potter|\bgrinch|\belf™|\bhot wheels|\blego|\bjurassic|\bnasa|\bmonchhichi|\bfrozen|\bsesame|\bgudetama|\bpaul frank|\bnintendo|\bfortnite|\broblox|\bsquishmallow|\bdc comics|\bsuperman|\bhulk|\bavengers|\bstitch|\btoy story|\bcars ©|\bnfl|\bnba|\bmlb|\bfifa|\bchelsea"),
  ('Graphic', 'Sports / Varsity', r"\bvarsity|\bcollege|\bcollegiate|\bathletic|\bnfl|\bnba|\bmlb|\bfootball|\bbasketball|\bbaseball|\bsoccer|\bfc\b|\bfifa|\bteam\b|\bjersey number|\bnumber (print|patch)|\bsport"),
  ('Graphic', 'Motorsport / Racing', r"\bformula 1|\bf1\b|\bracing|\brace car|\bmoto|\bmotocross|\bnascar|\bford\b|\bporsche|\bferrari|\bmustang|\bchequered|\bcheckered"),
  ('Graphic', 'Typography / Slogan', r"\bslogan|\btext (print|detail)|\blettering|\bletter|\bwording|\bmessage|\btypograph|\blogo"),
  ('Graphic', 'Western / Ranch', r"\bwestern|\bcowboy|\brodeo|\branch|\bdesert|\bhorse"),
  ('Graphic', 'Outdoor / Nature', r"\bmountain|\boutdoor|\bcamp(ing)?\b|\btrail|\bforest|\bnational park|\bhike|\bexplore"),
  # Silhouette
  ('Silhouette', 'Baggy / Loose', r"\bbaggy|\bloose\b|\bloose[- ]fit|\bslouch"),
  ('Silhouette', 'Wide-leg', r"\bwide[- ]leg|\bwide fit|\bwide\b"),
  ('Silhouette', 'Straight', r"\bstraight"),
  ('Silhouette', 'Slim / Skinny', r"\bslim|\bskinny|\btapered"),
  ('Silhouette', 'Relaxed', r"\brelaxed"),
  ('Silhouette', 'Barrel / Balloon / Carrot', r"\bbarrel|\bballoon|\bcarrot|\bhorseshoe|\bcurved leg"),
  ('Silhouette', 'Boxy / Oversized', r"\bboxy|\boversize|\bdrop(ped)? shoulder"),
  ('Silhouette', 'Cropped', r"\bcropped|\bcrop\b"),
  ('Silhouette', 'Jogger Cuff', r"\bjogger|\belastic(ated)? cuffs?|\bcuffed (hem|ankle)"),
  # Detail
  ('Detail', 'Cargo / Utility Pockets', r"\bcargo|\butility|\bflap pocket|\bbellows"),
  ('Detail', 'Patch Pockets', r"\bpatch pocket|\bchest pocket"),
  ('Detail', 'Pleats / Darts', r"\bpleat|\bdarts?\b|\bpintuck"),
  ('Detail', 'Elastic / Pull-on Waist', r"\belastic(ated)? waist|\bpull-on|\bdrawstring|\badjustable (inside )?waist"),
  ('Detail', 'Contrast Collar / Trim', r"\bcontrast(ing)? (collar|trim|piping|stitch)|\bcorduroy collar|\bpiping|\bringer"),
  ('Detail', 'Hood', r"\bhood(ed)?\b"),
  ('Detail', 'Snap / Zip Front', r"\bsnap[- ]button|\bsnaps\b|\bzip(per)?[- ]?(front|up|closure)|\bfull[- ]zip|\bhalf[- ]zip|\bquarter[- ]zip"),
  ('Detail', 'Distressed / Ripped', r"\bripped|\bdistress|\bdestroy|\bfray|\bfrayed|\braw hem"),
  ('Detail', 'Knee Patch / Double Knee', r"\bknee patch|\bdouble[- ]knee|\breinforced knee|\bcarpenter|\bhammer loop|\bpainter"),
  ('Detail', 'Belt / Buckle', r"\bbelt(ed)?\b|\bbuckle"),
  ('Detail', 'Fleece / Sherpa Lining', r"\b(fleece|sherpa|flannel|faux shearling|teddy)[- ]lin(ed|ing)|\blined\b"),
  # Technique (프린트 vs 자수 vs 패치 구분)
  ('Technique', 'Embroidery', r"\bembroider"),
  ('Technique', 'Patch / Appliqué', r"\bpatch(es)?\b(?! pocket)|\bappliqu|\bbadge|\bchenille"),
  ('Technique', 'Screen / Graphic Print', r"\bprint(ed)?\b"),
  ('Technique', 'Puff / Raised Print', r"\bpuff print|\braised print|\bhigh[- ]density|\b3d print|\btextured print|\bflock"),
  ('Technique', 'Topstitching', r"\btopstitch|\bcontrast stitch|\bstitching detail|\bvisible stitching"),
  # Theme
  ('Theme', 'Workwear / Utility', r"\bworkwear|\bcarpenter|\butility|\bcargo|\bcanvas|\bduck\b|\bchore|\bwork jacket|\bdouble[- ]knee|\bpainter"),
  ('Theme', 'Varsity / Collegiate', r"\bvarsity|\bcollege|\bcollegiate|\bletterman|\bacademy|\buniversity"),
  ('Theme', 'Preppy', r"\boxford|\bblazer|\bpolo\b|\bchino|\bpleat|\bcricket|\bargyle|\bcable|\brugby|\bsuit\b"),
  ('Theme', 'Outdoor / Gorpcore', r"\boutdoor|\bmountain|\btrail|\bhiking|\bfleece|\bripstop|\btechnical|\bwater[- ]repellent|\bwindbreaker|\banorak|\bpuffer"),
  ('Theme', 'Skate / Street', r"\bskate|\bstreet|\bgraffiti|\bbaggy|\bcargo|\bparachute"),
  ('Theme', 'Western', r"\bwestern|\bcowboy|\brodeo|\branch|\bsuede|\bfringe"),
  ('Theme', 'Vintage Sports', r"\bvintage|\bretro|\bringer|\bvarsity|\bathletic dept|\bclassic sport|\bthrowback"),
  ('Theme', 'Motorsport', r"\bformula 1|\bf1\b|\bracing|\bmoto|\bnascar"),
  ('Theme', 'Holiday / Festive', r"\bholiday|\bchristmas|\bxmas|\bgrinch|\belf\b|\belf™|\bsanta|\breindeer|\bsnowman|\bhanukkah|\bfestive|\bfair isle"),
]
TAGS = [(d, t, re.compile(p)) for d, t, p in TAGS]

# 컬러 패밀리: 컬러명/상품명 → 패밀리 ------------------------------------------------
COLORS = [
  ('Chocolate / Mocha', r"\bchocolate|\bmocha|\bespresso|\bcoffee|\bcocoa|\bdark brown|\bmink|\btobacco|\bchestnut|\bwalnut"),
  ('Brown / Camel', r"\bbrown|\bcamel|\btan\b|\btoffee|\bcaramel|\bcognac|\brust brown|\bcinnamon"),
  ('Beige / Sand / Khaki', r"\bbeige|\bsand|\bkhaki|\bstone|\btaupe|\boatmeal|\bbiscuit|\bnatural|\bmushroom|\bputty|\bdune"),
  ('Ecru / Cream', r"\becru|\bcream|\boff[- ]white|\bivory|\bvanilla|\bmilk|\bbone\b|\boat\b"),
  ('White', r"\bwhite\b"),
  ('Black', r"\bblack|\bjet\b|\bonyx"),
  ('Grey / Charcoal', r"\bgr[ae]y|\bcharcoal|\banthracite|\bheather|\bmarl|\bsilver|\bslate|\bpewter|\bgraphite"),
  ('Navy', r"\bnavy|\bmidnight|\bindigo|\bink\b|\bdark blue"),
  ('Light / Mid Blue', r"\blight blue|\bsky|\bpowder|\bbaby blue|\bblue\b|\bcobalt|\bdenim blue|\bsteel blue|\bcornflower|\bperiwinkle|\bchambray"),
  ('Light Wash Denim', r"\blight wash|\blight[- ]?denim|\bbleach|\bvintage blue|\bmid wash|\bmedium wash"),
  ('Dark Wash Denim', r"\bdark wash|\brinse|\braw denim|\bdark indigo"),
  ('Olive / Sage / Khaki Green', r"\bolive|\bsage|\bkhaki green|\barmy|\bmilitary|\bmoss|\bpistachio|\bmint|\bseafoam|\bcelery"),
  ('Forest / Dark Green', r"\bforest|\bhunter|\bbottle green|\bdark green|\bpine|\bemerald|\bgreen\b|\bkelly"),
  ('Burgundy / Wine', r"\bburgundy|\bwine|\bmaroon|\bbordeaux|\boxblood|\bmerlot|\bplum|\bberry|\bcherry"),
  ('Red', r"\bred\b|\bscarlet|\bcrimson|\btomato"),
  ('Rust / Orange', r"\brust|\borange|\bterracotta|\bburnt|\bcopper|\bpumpkin|\bginger|\bapricot|\bcoral"),
  ('Yellow / Butter / Mustard', r"\byellow|\bbutter|\bmustard|\blemon|\bgold(en)?\b|\bochre|\bsaffron"),
  ('Pink', r"\bpink|\brose\b|\bblush|\bfuchsia|\bmauve"),
  ('Purple / Lilac', r"\bpurple|\blilac|\blavender|\bviolet|\bgrape"),
]
COLORS = [(c, re.compile(p)) for c, p in COLORS]

DIMENSIONS = ['Category', 'Fabric', 'Color', 'Print', 'Graphic', 'Silhouette', 'Detail', 'Technique', 'Theme']

# 시즌 적합성 기본값(0~100) — 2027 FW/SP 개발 기준 전문가 초기값. 대시보드에서 조정 가능.
SEASON_DEFAULT = {
  'Faux Shearling / Sherpa': 85, 'Fleece / Sherpa Lining': 80, 'Flannel': 80, 'Corduroy': 85, 'Quilted / Padded': 80,
  'Puffer / Padded Jacket': 80, 'Herringbone / Tweed': 75, 'Holiday / Festive': 40, 'Linen / Linen-blend': 45,
  'Shorts': 45, 'Chambray / Seersucker': 50, 'Rain / Shell Jacket': 70,
}
