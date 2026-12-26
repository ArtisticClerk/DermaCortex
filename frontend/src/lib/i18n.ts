export interface CopyBundle {
  tagline: string;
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

export const COPY: CopyBundle = {
  tagline: 'Visual Skin Observations',
  stepLabels: ['Capture', 'Context', 'Analysis', 'Summary'],
  scopeSummary: 'Scope · 14 Patterns + Red Flags',
  captureTitle: 'Capture or upload a photo',
  captureLead:
    'One clear, focused photo centered on the area of interest with surrounding skin.',
  noImage: 'No image selected',
  dropHint: 'Use the camera buttons or drag & drop a photo here.',
  inputSource: 'Input Source',
  takePhoto: 'Take Photo',
  takePhotoSub: 'Opens Device Camera',
  photoLibrary: 'Photo Library',
  browseFiles: 'Browse Files',
  addAngleHint: 'Rear camera, native Photo Library, or local file.',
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
