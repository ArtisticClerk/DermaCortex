export type Lang = 'en' | 'hi';

export interface CopyBundle {
  tagline: string;
  nonDiagnosticBadge: string;
  stepLabels: [string, string, string, string];
  scopeSummary: string;
  captureTitle: string;
  captureLead: string;
  noImage: string;
  dropHint: string;
  inputSource: string;
  takePhoto: string;
  takePhotoSub: string;
  photoLibrary: string;
  browseFiles: string;
  addAngleHint: string;
  captureGuidelines: string;
  tips: [string, string, string, string];
  consentTitle: string;
  consentBody: string;
  viewPrivacy: string;
  continueBtn: string;
  contextTitle: string;
  contextLead: string;
  backBtn: string;
  runAnalysisBtn: string;
  analyzingTitle: string;
  summaryTitle: string;
  editContextBtn: string;
  copyBtn: string;
  shareBtn: string;
  saveTxtBtn: string;
  saveLocalBtn: string;
  savedLocalBadge: string;
  newCheckBtn: string;
  emergencyIndia: string;
  httpWarning: string;
  privacyTitle: string;
  footerNote: string;
}

const EN: CopyBundle = {
  tagline: 'Visual Skin Observations',
  nonDiagnosticBadge: 'POC Demo · Not a Diagnosis',
  stepLabels: ['Capture', 'Context', 'Analysis', 'Summary'],
  scopeSummary: 'Scope · 11 Common Patterns + Red-Flag Screening',
  captureTitle: 'Capture or upload a photo',
  captureLead:
    'Take one clear, focused photo centered on the area of interest, with a small margin of surrounding skin.',
  noImage: 'No image selected',
  dropHint: 'Use the rear camera, Photo Library, or drag & drop a photo.',
  inputSource: 'Input Source',
  takePhoto: 'Take Photo',
  takePhotoSub: 'Opens Device Camera',
  photoLibrary: 'Photo Library',
  browseFiles: 'Browse Files',
  addAngleHint: 'Phone & iPad rear camera, native Photo Library, or local file.',
  captureGuidelines: 'Capture Guidelines',
  tips: [
    'Natural daylight, flash off',
    'Center on the area of interest (15–20 cm)',
    'Include surrounding baseline skin',
    'Hold steady & tap to focus',
  ],
  consentTitle: 'Privacy & non-diagnostic consent *',
  consentBody:
    'Not a medical diagnosis or prescription. Photos are resized locally, stripped of EXIF/location tags, processed in memory, and discarded right after inference.',
  viewPrivacy: 'View Privacy Policy & Scope',
  continueBtn: 'Continue',
  contextTitle: 'Add quick context',
  contextLead:
    'Clinical history boosts accuracy at zero extra scan cost and runs hard-coded red-flag checks.',
  backBtn: 'Back',
  runAnalysisBtn: 'Run Analysis',
  analyzingTitle: 'Analyzing photo & context',
  summaryTitle: 'Observation Summary',
  editContextBtn: 'Edit Context',
  copyBtn: 'Copy Summary for Doctor',
  shareBtn: 'Share',
  saveTxtBtn: 'Save .txt',
  saveLocalBtn: 'Save to Device History',
  savedLocalBadge: 'Saved on device',
  newCheckBtn: 'New Check',
  emergencyIndia:
    'Emergency: In India call 112 or 108 immediately (or your local emergency service) if experiencing breathing trouble, lip/throat swelling, high fever, or severe rapidly spreading pain.',
  httpWarning:
    'Camera notice: This page is loaded over plain HTTP. Browsers require HTTPS (or localhost) for rear camera capture — Photo Library and Browse Files still work.',
  privacyTitle: 'Privacy Policy & Scope',
  footerNote:
    'POC Demo Disclaimer: DermaCortex is an experimental prototype for AI-assisted visual skin screening — not a medical diagnosis or substitute for a dermatologist. Images are processed in memory with EXIF stripped and discarded immediately after inference.',
};

const HI: CopyBundle = {
  tagline: 'त्वचा का दृश्य अवलोकन',
  nonDiagnosticBadge: 'POC डेमो · निदान नहीं',
  stepLabels: ['फ़ोटो', 'विवरण', 'विश्लेषण', 'सारांश'],
  scopeSummary: 'दायरा · 11 सामान्य पैटर्न + रेड-फ्लैग जाँच',
  captureTitle: 'फ़ोटो लें या अपलोड करें',
  captureLead:
    'प्रभावित हिस्से पर केंद्रित एक साफ़ फ़ोटो लें, जिसमें आस-पास की थोड़ी सामान्य त्वचा भी दिखे।',
  noImage: 'कोई फ़ोटो चुनी नहीं गई',
  dropHint: 'कैमरा, फ़ोटो लाइब्रेरी या ड्रैग एंड ड्रॉप से एक फ़ोटो चुनें।',
  inputSource: 'फ़ोटो स्रोत',
  takePhoto: 'फ़ोटो खींचें',
  takePhotoSub: 'डिवाइस का कैमरा खुलता है',
  photoLibrary: 'फ़ोटो लाइब्रेरी',
  browseFiles: 'फ़ाइल चुनें',
  addAngleHint: 'फ़ोन/iPad रियर कैमरा, फ़ोटो लाइब्रेरी या फ़ाइल चुनें।',
  captureGuidelines: 'अच्छी फ़ोटो के सुझाव',
  tips: [
    'प्राकृतिक रोशनी में, फ़्लैश बंद रखें',
    'प्रभावित हिस्से पर केंद्रित रखें (15–20 सेमी)',
    'आस-पास की सामान्य त्वचा भी शामिल करें',
    'फ़ोन स्थिर रखें और फ़ोकस करें',
  ],
  consentTitle: 'गोपनीयता एवं गैर-निदान सहमति *',
  consentBody:
    'यह चिकित्सीय निदान या पर्ची नहीं है। फ़ोटो आपके डिवाइस पर छोटी की जाती है, EXIF/लोकेशन हटाया जाता है और विश्लेषण के बाद तुरंत मिटा दी जाती है।',
  viewPrivacy: 'गोपनीयता नीति और दायरा देखें',
  continueBtn: 'आगे बढ़ें',
  contextTitle: 'त्वरित विवरण जोड़ें',
  contextLead:
    'इतिहास जोड़ने से बिना अतिरिक्त लागत सटीकता बढ़ती है और सुरक्षा जाँच चलती है।',
  backBtn: 'वापस',
  runAnalysisBtn: 'विश्लेषण करें',
  analyzingTitle: 'फ़ोटो व विवरण की समीक्षा',
  summaryTitle: 'अवलोकन सारांश',
  editContextBtn: 'विवरण बदलें',
  copyBtn: 'डॉक्टर के लिए कॉपी करें',
  shareBtn: 'शेयर करें',
  saveTxtBtn: '.txt सहेजें',
  saveLocalBtn: 'डिवाइस इतिहास में सहेजें',
  savedLocalBadge: 'डिवाइस पर सहेजा गया',
  newCheckBtn: 'नई जाँच',
  emergencyIndia:
    'आपातकाल: साँस लेने में तकलीफ़, होंठ/गले में सूजन, तेज़ बुख़ार या तेज़ी से फैलते दर्द पर भारत में तुरंत 112 या 108 पर कॉल करें।',
  httpWarning:
    'कैमरा सूचना: यह पेज सामान्य HTTP पर खुला है। रियर कैमरे के लिए HTTPS (या localhost) आवश्यक है — फ़ोटो लाइब्रेरी और फ़ाइल ब्राउज़ काम करते हैं।',
  privacyTitle: 'गोपनीयता नीति एवं दायरा',
  footerNote:
    'POC डेमो अस्वीकरण: DermaCortex एक प्रयोगात्मक प्रोटोटाइप है — यह चिकित्सीय निदान या त्वचा विशेषज्ञ का विकल्प नहीं है। फ़ोटो EXIF हटाकर केवल मेमोरी में प्रोसेस होती है और तुरंत मिटा दी जाती है।',
};

export const COPY: Record<Lang, CopyBundle> = { en: EN, hi: HI };

const LANG_KEY = 'dc-lang';

export function readStoredLang(): Lang {
  try {
    return localStorage.getItem(LANG_KEY) === 'hi' ? 'hi' : 'en';
  } catch {
    return 'en';
  }
}

export function storeLang(lang: Lang): void {
  try {
    localStorage.setItem(LANG_KEY, lang);
  } catch {
    // Ignore blocked storage in private browsing.
  }
}
