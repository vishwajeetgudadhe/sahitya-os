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
