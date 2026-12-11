साहित्य OS · फोनवरचं अ‍ॅप (Sahitya OS, the phone app)
=====================================================

हा फोल्डर म्हणजेच संपूर्ण अ‍ॅप. एकदा उघडलं की इंटरनेटशिवाय चालतं. तुमची वही फोनवरच राहते; कोणत्याही सर्व्हरवर जात नाही.

१. फोल्डर वेबवर ठेवा (https हवं; कुठलंही static hosting चालतं):
   • GitHub Pages: नवा repository करा, या फोल्डरमधल्या सगळ्या फाइल्स upload करा, मग Settings → Pages → Deploy from a branch → main, / (root).
   • Netlify Drop: app.netlify.com/drop उघडा, आधी (मोफत) खात्यात sign in करा, मग हा फोल्डर पानावर ओढून टाका. खात्याशिवाय टाकलेली साइट तासाभरात claim केली नाही तर पुसली जाते.
२. iPhone वर तो दुवा Safari मध्ये उघडा.
३. पत्त्याच्या पट्टीजवळचं ⋯ → Share → Add to Home Screen → ‘Open as Web App’ चालू ठेवून Add. (जुन्या iOS मध्ये: खालचं Share बटण → Add to Home Screen.)
   यापुढे Home Screen वरच्या ‘साहित्य OS’ मधूनच उघडा.

Claude मधली वही इथे आणायची: Claude मधल्या साहित्य OS मध्ये ‘डेटा’ → ‘सगळं निर्यात करा (.zip)’. इथे ‘डेटा’ → ‘आयात’ → ती फाइल. जे नवं आहे तेवढंच घेतलं जातं, म्हणून पुन्हा केलं तरी चालतं.
प्रत (बॅकअप): ‘डेटा’ → ‘सगळं निर्यात करा’ → Save to Files (iCloud Drive). अधूनमधून करा.
यंत्र (ऐच्छिक): ‘डेटा’ → ‘यंत्र, तुमच्या किल्लीवर’ → Anthropic API किल्ली (console.anthropic.com). किल्ली फोनवरच राहते आणि फक्त api.anthropic.com कडे जाते.

Files मधून index.html थेट उघडल्यास अ‍ॅप म्हणून चालत नाही: iOS ला ते https वरून दिलेलं लागतं.

-----------------------------------------------------

This folder is the whole app. Once opened it works offline. Your notebook stays on the phone; nothing goes to any server.

1. Put the folder on the web (it needs https; any static host works):
   • GitHub Pages: make a repository, upload every file in this folder, then Settings → Pages → Deploy from a branch → main, / (root).
   • Netlify Drop: open app.netlify.com/drop, sign in to a (free) account first, then drag this folder onto the page. A site dropped without an account is deleted within an hour unless you claim it.
2. On the iPhone, open that link in Safari.
3. Tap ⋯ next to the address bar → Share → Add to Home Screen → keep ‘Open as Web App’ on → Add. (Older iOS: the Share button at the bottom → Add to Home Screen.)
   From then on, open it from ‘साहित्य OS’ on the Home Screen.

Bringing your notebook over from Claude: in Sahitya OS inside Claude, Data → Export everything (.zip). Here, Data → Import → that file. Only what is new is taken, so repeating it is safe.
Backups: Data → Export everything → Save to Files (iCloud Drive). Do it now and then.
The machine (optional): Data → The machine, on your own key → an Anthropic API key (console.anthropic.com). The key stays on the phone and is sent only to api.anthropic.com.

Opening index.html straight from the Files app does not work as an app: iOS needs it served over https.

Updating: replace the files on the host with a newer build. The app notices on its next launch and offers to reload; your notebook is untouched.

Fonts: Mukta (Ek Type) and Tiro Devanagari Marathi (Tiro Typeworks), SIL Open Font License 1.1, see fonts/OFL-*.txt.

=====================================================
नवं (११ डिसेंबर २०२६) · What is new
=====================================================

अद्ययावत करताना (महत्त्वाचं): radar.json वगळून बाकी सगळ्या फाइल्स upload करा. radar.json GitHub आपोआप भरतं; जुनी प्रत टाकली तर लेख हरवतात. तुमची वही, ‘नंतर’, ‘वहीत घेतलं’, ‘सोडलं’ आणि पाहिलेले सगळे लेख फोनवरच राहतात; नव्या आवृत्तीने काहीही पुसलं जात नाही.

• आवक: फक्त लेख, कविता, कथा. यूट्यूब व्हिडिओ आता ‘ऐका-पाहा’मध्ये (‘तुमच्या चॅनेलवरचे नवे व्हिडिओ’), गटवार, शोधासह.
• आवकेत शोध: शब्द, लेखक, शीर्षक, वर्ष; सगळ्या स्थितींत. ‘संपूर्ण मजकुरात शोधा’ स्रोतांच्या संकेतस्थळांवरच लेखांच्या आतला मजकूर शोधतं.
• प्रकार (कविता, कथा, लेख, समीक्षा, मुलाखती, अनुवाद) आणि एका स्रोताचे लेख वर्षवार.
• आजचं वाचन: रोज जुन्या लेखांतून पाच, वेगवेगळ्या स्रोतांतून.
• वाचक: ‘वाचा’ दाबलं की लेख ॲपमध्येच उघडतो (समालोचन, सदानीरा, नया पथ, सम्मुख, नान्दीपाठ, रेख़्ता ब्लॉग). कोणत्याही शब्दावर टॅप केलं की अर्थ खाली उघडतो; ‘शब्दसंपदेत ठेवा’ दाबलं की शब्द वाक्य आणि स्रोतासह जपला जातो. ओळी निवडल्या की ‘उतारा वहीत ठेवा’.
• अर्थ: हिंदी व मराठी वर्डनेट (हिंदी/मराठीत अर्थ, उदाहरण, समानार्थी), प्लॅट्स (उर्दू-हिंदी-इंग्रजी, १८८४), बिंबकोशमधला मोल्सवर्थ आणि मराठी–इंग्रजी कोश; दुवे: DSAL चे हिंदी कोश, हिन्दवी, रेख़्ता. नाही सापडलं तर ‘यंत्राला विचारा’: त्या वाक्यातला अर्थ.
• तत्त्वज्ञ: ‘लेखक’ → ‘तत्त्वज्ञ’: १५३ तत्त्वज्ञ, १२ परंपरा, काळानुसार; दर आठवड्याला एक, सोबत बाळगायला एक प्रश्न.
• यंत्र मोफत: ‘डेटा’ पानावर Google Gemini किल्ली (aistudio.google.com). बिंबकोशमध्ये ठेवलेली किल्ली इथेही आपोआप चालते.

शब्दकोश एकदाच तयार करा (सुमारे अर्धा तास, GitHub च्या संगणकावर):
१. kosh.py आणि .github/workflows/kosh.yml या दोन्ही फाइल्स repository मध्ये असाव्यात (या फोल्डरसोबत येतात).
२. GitHub वर repository → Actions → डावीकडे ‘Build dictionaries’ → Run workflow → Run workflow.
३. हिरवी खूण आली की kosh फोल्डर repository मध्ये येतो; अ‍ॅप पुन्हा उघडा. लाल खूण आली तर त्या पायरीचा log (पहिल्या --- पासून) Claude ला पाठवा.
तोपर्यंतही टॅपवर अर्थ चालतो: मोल्सवर्थ (बिंबकोशमधून), दुवे आणि यंत्र.
हिंदी व मराठी वर्डनेट: IndoWordNet, CFILT, IIT Bombay. प्लॅट्स: J. T. Platts (1884, सार्वजनिक), DSAL (University of Chicago) वरचा टंकलिखित मजकूर. वैयक्तिक, बिनव्यावसायिक वापरासाठी, श्रेयासह.

-----------------------------------------------------

Updating (important): upload every file except radar.json. GitHub fills radar.json itself; an old copy loses posts. Your notebook, your Later / Kept / Let go, and every post you have seen stay on the phone; a new version erases nothing.

• Inbox: posts, poems and stories only. YouTube videos now live under Watch & listen ("New from your channels"), by group, searchable.
• Inbox search: word, author, title, year, across every status. "Search the full text" runs the search on the sources' own sites, inside the posts.
• Kinds (poems, stories, essays, criticism, interviews, translations), and one source's posts by year.
• Today's reading: five older posts a day, from different sources.
• Reader: "Read" opens the post inside the app (Samalochan, Sadaneera, Naya Path, Sammukh, Naandipath, the Rekhta blog). Tap any word for its meaning; "Keep the word" saves it with its sentence and source. Select lines to keep the passage in your notebook.
• Meanings: Hindi and Marathi WordNet (meanings in Hindi and Marathi, an example, synonyms), Platts (Urdu–Hindi–English, 1884), Molesworth and the Marathi–English list from Bimbkosh; links to DSAL's Hindi dictionaries, Hindwi and Rekhta. When nothing is found, "Ask the machine": the meaning in that sentence.
• Philosophers: Writers → Philosophers: 153 philosophers in 12 traditions, by age; one a week, with a question to carry.
• A free machine: a Google Gemini key on the Data page (aistudio.google.com). A key saved in Bimbkosh works here too.

Build the dictionaries once (about half an hour, on GitHub's computer):
1. kosh.py and .github/workflows/kosh.yml must be in the repository (they come with this folder).
2. On GitHub: the repository → Actions → "Build dictionaries" on the left → Run workflow → Run workflow.
3. When it turns green, a kosh folder appears in the repository; reopen the app. If it turns red, send Claude the log of that step (from the first ---).
Until then, meaning on tap still works: Molesworth (from Bimbkosh), the links and the machine.
Hindi and Marathi WordNet: IndoWordNet, CFILT, IIT Bombay. Platts: J. T. Platts (1884, public domain), typed text from DSAL (University of Chicago). For personal, non-commercial use, with credit.
