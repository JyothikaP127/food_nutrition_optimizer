"""Curated catalogue of common Indian / South Indian ingredients, their aliases and USDA FDC mappings.

Version: indian-ingredients-v2 (v1 prepared 2026-10-13; v2 adds water, honey, salted butter and common recipe
spellings found while linking recipes; prepared by searching the imported FDC data; to be reviewed by the project owner). Loaded with `python -m app.importers.ingredients`.

A mapping is included only when the FDC description identifies the SAME food in the SAME state
(same species/part, raw or dry as bought, same processing). The exact FDC description is pinned and
checked at load time, so a wrong id can never load silently. When both datasets have the food, the
candidate reporting all five core nutrients (energy, protein, fat, carbohydrate, fiber) is used,
preferring Foundation Foods when both are complete.

Entries with `fdc=None` are deliberately UNRESOLVED: they exist (with aliases) so recipes can be matched
to them later, but they contribute no nutrition until a defensible source is found.
Aliases are regional names (Hindi, Tamil, Kannada, Telugu, Malayalam) in Latin script, lower case.
"""

from dataclasses import dataclass

CATALOG_VERSION = "indian-ingredients-v2"
CATALOG_FAMILY = "indian-ingredients-"  # every version of this catalogue; newer versions supersede older mappings

SR = "usda_fdc_sr_legacy"
FOUNDATION = "usda_fdc_foundation"


@dataclass(frozen=True)
class FdcRef:
    source_code: str
    fdc_id: str
    description: str  # exact FDC description, verified at load time


@dataclass(frozen=True)
class CatalogEntry:
    name: str
    aliases: tuple[str, ...]
    fdc: FdcRef | None
    rationale: str


def _e(name: str, aliases: tuple[str, ...], fdc: FdcRef | None, rationale: str) -> CatalogEntry:
    return CatalogEntry(name, aliases, fdc, rationale)


CATALOG: tuple[CatalogEntry, ...] = (
    # --- Grains and flours -----------------------------------------------------------------------
    _e("long grain white rice", ("long-grain white rice",),
       FdcRef(FOUNDATION, "2512381", "Rice, white, long grain, unenriched, raw"),
       "Same grain type and processing; Indian rice is not enriched."),
    _e("white rice", ("rice", "raw rice", "chawal", "arisi", "akki", "biyyam"), None,
       "Grain length/variety unspecified (sona masoori and ponni are medium grain); FDC long- vs medium-grain differ by ~7% protein."),
    _e("basmati rice", ("basmati",), None, "No basmati-specific FDC food."),
    _e("long grain brown rice", ("brown rice",),
       FdcRef(FOUNDATION, "2512380", "Rice, brown, long grain, unenriched, raw"), "Same grain and processing."),
    _e("rice flour", ("chawal ka atta", "arisi maavu", "akki hittu", "biyyam pindi"),
       FdcRef(SR, "169714", "Rice flour, white, unenriched"), "White rice flour, not enriched."),
    _e("whole wheat flour", ("atta", "gehun ka atta", "chapati flour", "godhi hittu"),
       FdcRef(SR, "168893", "Wheat flour, whole-grain (Includes foods for USDA's Food Distribution Program)"),
       "Atta is whole-grain wheat flour."),
    _e("maida", ("all-purpose flour", "all purpose flour", "refined flour", "plain flour"),
       FdcRef(SR, "169761", "Wheat flour, white, all-purpose, unenriched"), "Refined white wheat flour, not enriched in India."),
    _e("semolina", ("rava", "sooji", "suji", "bombay rava", "upma rava"),
       FdcRef(FOUNDATION, "2003588", "Flour, semolina, coarse and semi-coarse"),
       "Rava/sooji is coarse durum/wheat semolina; Foundation item reports all core nutrients."),
    _e("besan", ("gram flour", "chickpea flour", "kadalai maavu", "kadale hittu", "senaga pindi"),
       FdcRef(SR, "174288", "Chickpea flour (besan)"), "FDC names it besan."),
    # --- Pulses ----------------------------------------------------------------------------------
    _e("pigeon peas", ("whole toor", "red gram"),
       FdcRef(SR, "172436", "Pigeon peas (red gram), mature seeds, raw"), "Whole dry pigeon peas (FDC: red gram)."),
    _e("toor dal", ("arhar dal", "tuvar dal", "toovar dal", "thuvaram paruppu", "togari bele", "kandi pappu"), None,
       "Split, dehulled pigeon peas; FDC only has whole seeds (dehulling changes fibre)."),
    _e("masoor dal", ("red lentils", "split red lentils", "pink lentils"),
       FdcRef(SR, "174284", "Lentils, pink or red, raw"), "FDC pink/red lentils are the dehulled red lentil."),
    _e("whole green moong", ("green gram", "mung beans", "sabut moong", "pachai payaru", "hesaru kalu", "pesalu"),
       FdcRef(SR, "174256", "Mung beans, mature seeds, raw"), "Whole dry mung beans."),
    _e("moong dal", ("yellow moong dal", "split moong dal", "pasi paruppu", "hesaru bele", "pesara pappu"), None,
       "Split, dehulled mung beans; FDC only has whole seeds."),
    _e("whole urad", ("black gram", "sabut urad", "whole black urad"),
       FdcRef(SR, "174259", "Mungo beans, mature seeds, raw"), "Mungo bean = Vigna mungo = urad, whole seed."),
    _e("urad dal", ("white urad dal", "split black gram", "ulundu", "ulutham paruppu", "uddina bele", "minapappu"), None,
       "Split, dehulled black gram; FDC only has whole seeds."),
    _e("chickpeas", ("kabuli chana", "chole", "garbanzo beans", "white chana"),
       FdcRef(SR, "173756", "Chickpeas (garbanzo beans, bengal gram), mature seeds, raw"), "Whole dry chickpeas."),
    _e("chana dal", ("split bengal gram", "kadalai paruppu", "kadale bele", "senaga pappu"), None,
       "Split, dehulled desi chickpea; FDC only has whole chickpeas."),
    _e("rajma", ("red kidney beans", "kidney beans"),
       FdcRef(SR, "173744", "Beans, kidney, red, mature seeds, raw"), "Whole dry red kidney beans."),
    _e("black-eyed peas", ("lobia", "chawli", "karamani", "alasande", "bobbarlu"),
       FdcRef(SR, "173758", "Cowpeas, common (blackeyes, crowder, southern), mature seeds, raw"), "Dry black-eyed cowpeas."),
    # --- Vegetables and herbs --------------------------------------------------------------------
    _e("onion", ("onions", "pyaz", "pyaaz", "vengayam", "eerulli", "ullipaya", "savala"),
       FdcRef(SR, "170000", "Onions, raw"), "Raw onion."),
    _e("tomato", ("tomatoes", "tamatar", "thakkali", "tomato hannu"),
       FdcRef(SR, "170457", "Tomatoes, red, ripe, raw, year round average"), "Raw ripe red tomato."),
    _e("potato", ("potatoes", "aloo", "urulaikilangu", "aloogadde", "bangaladumpa"),
       FdcRef(SR, "170026", "Potatoes, flesh and skin, raw"), "Raw potato."),
    _e("garlic", ("lehsun", "lahsun", "poondu", "bellulli", "vellulli", "veluthulli"),
       FdcRef(FOUNDATION, "1104647", "Garlic, raw"), "Raw garlic; Foundation complete."),
    _e("ginger", ("fresh ginger", "adrak", "inji", "shunti", "allam"),
       FdcRef(SR, "169231", "Ginger root, raw"), "Fresh ginger root."),
    _e("green chilli", ("green chillies", "green chili", "hari mirch", "pachai milagai", "hasi menasinakai", "pachi mirapakaya"),
       FdcRef(SR, "170497", "Peppers, hot chili, green, raw"), "Fresh green hot chilli."),
    _e("carrot", ("carrots", "gajar"), FdcRef(SR, "170393", "Carrots, raw"), "Raw carrot."),
    _e("cauliflower", ("gobi", "phool gobi"), FdcRef(FOUNDATION, "2685573", "Cauliflower, raw"), "Raw cauliflower; Foundation complete."),
    _e("cabbage", ("patta gobhi", "muttaikose", "kosu", "cabbage leaves"), FdcRef(SR, "169975", "Cabbage, raw"), "Raw cabbage."),
    _e("spinach", ("palak", "pasalai keerai"), FdcRef(SR, "168462", "Spinach, raw"), "Raw spinach (Spinacia oleracea)."),
    _e("brinjal", ("eggplant", "aubergine", "baingan", "kathirikai", "badanekai", "vankaya"),
       FdcRef(FOUNDATION, "2685577", "Eggplant, raw"), "Same species (Solanum melongena); Foundation complete."),
    _e("okra", ("bhindi", "ladies finger", "lady finger", "vendakkai", "bendekai", "bendakaya"),
       FdcRef(SR, "169260", "Okra, raw"), "Raw okra."),
    _e("green peas", ("peas", "matar", "hara matar", "pattani"), FdcRef(SR, "170419", "Peas, green, raw"), "Raw green peas."),
    _e("cucumber", ("kheera", "vellarikai", "southekai"),
       FdcRef(SR, "168409", "Cucumber, with peel, raw"), "Raw cucumber; SR item includes fibre (Foundation lacks it)."),
    _e("bottle gourd", ("lauki", "doodhi", "ghiya", "sorakkai", "sorekai", "anapakaya", "calabash"),
       FdcRef(SR, "169232", "Gourd, white-flowered (calabash), raw"), "Lagenaria siceraria = calabash."),
    _e("bitter gourd", ("karela", "bitter melon", "pavakkai", "hagalakai", "kakarakaya"),
       FdcRef(SR, "168393", "Balsam-pear (bitter gourd), pods, raw"), "FDC names it bitter gourd (pods)."),
    _e("drumstick", ("drumsticks", "moringa pods", "murungakkai", "nugge kayi", "munagakaya"),
       FdcRef(SR, "170483", "Drumstick pods, raw"), "Moringa pods."),
    _e("drumstick leaves", ("moringa leaves", "murungai keerai", "nugge soppu"),
       FdcRef(SR, "168416", "Drumstick leaves, raw"), "Moringa leaves."),
    _e("coriander leaves", ("cilantro", "dhania leaves", "hara dhania", "kothamalli", "kothambari soppu", "kothimeera"),
       FdcRef(SR, "169997", "Coriander (cilantro) leaves, raw"), "Fresh coriander leaves."),
    _e("mint leaves", ("mint", "pudina", "spearmint"), FdcRef(SR, "173475", "Spearmint, fresh"),
       "Indian pudina is spearmint (Mentha spicata)."),
    _e("curry leaves", ("kadi patta", "kari patta", "karuveppilai", "karibevu", "karivepaku", "kariveppila"), None,
       "No FDC food for curry leaves (Murraya koenigii)."),
    _e("beetroot", ("beet", "beets", "chukandar"), FdcRef(FOUNDATION, "2685576", "Beets, raw"), "Raw beetroot; Foundation complete."),
    _e("white radish", ("mooli", "mullangi", "moolangi", "daikon"),
       FdcRef(SR, "168451", "Radishes, oriental, raw"), "Indian mooli is the white oriental (daikon-type) radish."),
    _e("french beans", ("green beans", "string beans"),
       FdcRef(FOUNDATION, "2346400", "Beans, snap, green, raw"), "Raw green (snap) beans; Foundation complete."),
    # --- Coconut, fruit, sweeteners, salt --------------------------------------------------------
    _e("fresh coconut", ("grated coconut", "nariyal", "thengai", "tenkaya", "kobbari", "thenga"),
       FdcRef(SR, "170169", "Nuts, coconut meat, raw"), "Fresh coconut meat (grated)."),
    _e("desiccated coconut", ("dry coconut powder", "unsweetened desiccated coconut"),
       FdcRef(SR, "170170", "Nuts, coconut meat, dried (desiccated), not sweetened"), "Unsweetened desiccated coconut."),
    _e("coconut milk", ("thengai paal", "nariyal doodh"),
       FdcRef(SR, "170172", "Nuts, coconut milk, raw (liquid expressed from grated meat and water)"),
       "Made by pressing grated coconut with water, as in Indian cooking."),
    _e("lemon juice", ("nimbu ras", "elumichai saaru"), FdcRef(SR, "167747", "Lemon juice, raw"), "Fresh lemon juice."),
    _e("tamarind", ("imli", "puli", "hunase", "chintapandu", "tamarind pulp"),
       FdcRef(SR, "167763", "Tamarinds, raw"), "Tamarind pulp (edible portion)."),
    _e("sugar", ("white sugar", "cheeni", "sakkarai"), FdcRef(SR, "169655", "Sugars, granulated"), "Granulated white sugar."),
    _e("jaggery", ("gur", "vellam", "bella", "bellam", "sharkara"), None, "No FDC food for jaggery."),
    _e("salt", ("namak", "uppu", "table salt"), FdcRef(SR, "173468", "Salt, table"), "Table salt."),
    _e("water", ("drinking water", "tap water", "paani", "thanni", "neeru"),
       FdcRef(SR, "173647", "Beverages, water, tap, drinking"),
       "Drinking water; FDC reports 0 for energy, protein, fat, carbohydrate and fibre."),
    _e("honey", ("shahad", "madhu", "then"), FdcRef(SR, "169640", "Honey"), "Honey."),
    # --- Dairy and fats --------------------------------------------------------------------------
    _e("whole milk", ("whole cow milk", "full fat cow milk"),
       FdcRef(SR, "172217", "Milk, whole, 3.25% milkfat, without added vitamin A and vitamin D"),
       "Whole cow's milk; Indian milk is not vitamin-fortified."),
    _e("milk", ("doodh", "paal", "haalu", "palu"), None,
       "Fat content unspecified (toned 3%, full-cream 6%, buffalo milk differ)."),
    _e("whole milk yogurt", ("whole milk curd", "plain yogurt"),
       FdcRef(SR, "171284", "Yogurt, plain, whole milk"), "Plain whole-milk yogurt; SR item includes fibre."),
    _e("curd", ("dahi", "thayir", "mosaru", "perugu", "thairu"), None,
       "Home-set curd varies with the milk used (toned/full-cream/buffalo)."),
    _e("ghee", ("clarified butter", "nei", "neyyi", "tuppa", "desi ghee"),
       FdcRef(SR, "171314", "Butter, Clarified butter (ghee)"), "FDC names it ghee."),
    _e("unsalted butter", ("white butter", "makhan"), FdcRef(SR, "173430", "Butter, without salt"), "Unsalted butter."),
    _e("salted butter", ("table butter",), FdcRef(SR, "173410", "Butter, salted"), "Salted butter."),
    _e("butter", (), None, "Salted or unsalted not specified (they differ in sodium; the core nutrients are close but not identical)."),
    _e("oil", ("cooking oil", "vegetable oil", "refined oil"), None, "Type of oil not specified."),
    _e("paneer", (), None, "No FDC food for paneer (western cottage cheese is a different product)."),
    _e("coconut oil", ("thengai ennai", "kobbari enne", "velichenna"), FdcRef(SR, "171412", "Oil, coconut"), "Coconut oil."),
    _e("sesame oil", ("gingelly oil", "til oil", "nallennai", "ellenne", "nuvvula nune"),
       FdcRef(SR, "171016", "Oil, sesame, salad or cooking"), "Untoasted sesame (gingelly) oil."),
    _e("mustard oil", ("sarson ka tel", "kadugu ennai"), FdcRef(SR, "172337", "Oil, mustard"), "Mustard oil."),
    _e("groundnut oil", ("peanut oil", "kadalai ennai", "kadalekai enne", "verusenaga nune"),
       FdcRef(SR, "171410", "Oil, peanut, salad or cooking"), "Peanut (groundnut) oil."),
    _e("sunflower oil", ("refined sunflower oil",), None,
       "FDC has several fatty-acid variants (high-oleic, linoleic); the variant sold is not specified."),
    # --- Spices ----------------------------------------------------------------------------------
    _e("turmeric powder", ("turmeric", "haldi", "manjal", "manjal thool", "arishina", "pasupu"),
       FdcRef(SR, "172231", "Spices, turmeric, ground"), "Ground turmeric."),
    _e("cumin seeds", ("cumin", "jeera", "jeeragam", "jeerige", "jeelakarra"),
       FdcRef(SR, "170923", "Spices, cumin seed"), "Cumin seed."),
    _e("mustard seeds", ("rai", "sarson", "kadugu", "sasive", "avalu"), None,
       "Indian brown/black mustard (Brassica juncea/nigra); the FDC item is ground mustard seed of unstated species."),
    _e("red chilli powder", ("chilli powder", "lal mirch powder", "milagai thool", "khara pudi", "kashmiri chilli powder"),
       FdcRef(SR, "170932", "Spices, pepper, red or cayenne"),
       "Ground dried red chilli. NOT FDC 'Spices, chili powder', which is a US blend with cumin and garlic."),
    _e("coriander powder", ("coriander seeds", "dhania powder", "dhania seeds", "malli", "malli thool", "kothambari beeja"),
       FdcRef(SR, "170922", "Spices, coriander seed"), "Coriander seed (whole or ground)."),
    _e("cardamom", ("green cardamom", "elaichi", "elakkai", "yelakki"), FdcRef(SR, "170919", "Spices, cardamom"), "Cardamom."),
    _e("cloves", ("laung", "lavang", "lavangam", "krambu"), FdcRef(SR, "171321", "Spices, cloves, ground"), "Cloves."),
    _e("cinnamon", ("dalchini", "pattai", "chakke"), None,
       "Indian dalchini is often cassia; the FDC item doesn't state the species."),
    _e("black pepper", ("kali mirch", "peppercorns", "black peppercorns", "whole black peppercorns", "black pepper powder", "ground black pepper", "milagu", "menasu", "miriyalu", "kurumulaku"),
       FdcRef(SR, "170931", "Spices, pepper, black"), "Black pepper."),
    _e("fenugreek seeds", ("methi seeds", "methi dana", "vendhayam", "menthya", "menthulu", "uluva"),
       FdcRef(SR, "171324", "Spices, fenugreek seed"), "Fenugreek seed."),
    _e("fennel seeds", ("saunf", "sombu", "badi saunf", "sompu"), FdcRef(SR, "171323", "Spices, fennel seed"), "Fennel seed."),
    _e("bay leaf", ("tej patta", "biryani leaf", "brinji ilai"), None,
       "Indian tej patta is Cinnamomum tamala; FDC 'bay leaf' is bay laurel (Laurus nobilis)."),
    _e("asafoetida", ("hing", "perungayam", "ingu", "inguva", "kayam"), None, "No FDC food for asafoetida."),
    _e("garam masala", ("garam masala powder",), None, "Spice blend with no standard composition."),
    _e("dry red chillies", ("dry red chilli", "dried red chillies", "whole red chillies", "byadgi chilli"), None,
       "Whole dried red chillies of unstated variety; FDC only has ground cayenne."),
    _e("ginger garlic paste", ("ginger-garlic paste",), None, "A blend with no standard ginger:garlic ratio."),
    # --- Nuts and eggs ---------------------------------------------------------------------------
    _e("cashews", ("cashew nuts", "kaju", "mundiri", "godambi", "jeedipappu"),
       FdcRef(FOUNDATION, "2515374", "Nuts, cashew nuts, raw"), "Raw cashews; Foundation complete."),
    _e("peanuts", ("groundnuts", "moongphali", "verkadalai", "kadalekai", "palli", "nilakadala"),
       FdcRef(SR, "172430", "Peanuts, all types, raw"), "Raw peanuts."),
    _e("almonds", ("badam",), FdcRef(FOUNDATION, "2346393", "Nuts, almonds, whole, raw"), "Raw whole almonds; Foundation complete."),
    _e("egg", ("eggs", "whole eggs", "anda", "muttai", "motte", "guddu", "mutta"), FdcRef(SR, "171287", "Egg, whole, raw, fresh"),
       "Whole raw hen's egg."),
)
