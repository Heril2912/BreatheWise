// Hero and Photo Overlay Contrast Calculation Script — Graphite & Cloud White Palette
// Computes exact relative luminance and contrast ratios for all text overlay elements.

function parseHex(hex) {
  let c = hex.replace('#', '').trim();
  if (c.length === 3) {
    c = c.split('').map(x => x + x).join('');
  }
  const num = parseInt(c, 16);
  return [(num >> 16) & 255, (num >> 8) & 255, num & 255];
}

function getLuminance([r, g, b]) {
  const a = [r, g, b].map(v => {
    v /= 255;
    return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * a[0] + 0.7152 * a[1] + 0.0722 * a[2];
}

function getContrast(hex1, hex2) {
  const l1 = getLuminance(parseHex(hex1));
  const l2 = getLuminance(parseHex(hex2));
  const lighter = Math.max(l1, l2);
  const darker = Math.min(l1, l2);
  return (lighter + 0.05) / (darker + 0.05);
}

function blend(fgHex, bgHex, alpha) {
  const fg = parseHex(fgHex);
  const bg = parseHex(bgHex);
  const r = Math.round(fg[0] * alpha + bg[0] * (1 - alpha));
  const g = Math.round(fg[1] * alpha + bg[1] * (1 - alpha));
  const b = Math.round(fg[2] * alpha + bg[2] * (1 - alpha));
  return `#${((1 << 24) + (r << 16) + (g << 8) + b).toString(16).slice(1)}`;
}

console.log('--- Graphite Hero (Forest Light) Contrast Audit ---');
let allPass = true;

// Hero Video: hero-forest-light.mp4 with base tone #4A583B
// Scrim is dark graphite #1C1D20 at 82% alpha over photo base
const heroEffectiveBg = blend('#1C1D20', '#4A583B', 0.82);
const heroHeadlineRatio = getContrast('#F2F4F1', heroEffectiveBg);
const heroSubtitleRatio = getContrast('#B4B8B2', heroEffectiveBg);

const passHeroHeadline = heroHeadlineRatio >= 4.5;
const passHeroSubtitle = heroSubtitleRatio >= 7.0;
if (!passHeroHeadline || !passHeroSubtitle) allPass = false;

console.log(`Hero Forest Video Effective BG: ${heroEffectiveBg}`);
console.log(`  Headline (#F2F4F1 on Scrim) | Ratio: ${heroHeadlineRatio.toFixed(2)}:1 | ${passHeroHeadline ? 'PASS (WCAG AA)' : 'FAIL'}`);
console.log(`  Subtitle (#B4B8B2 on Scrim) | Ratio: ${heroSubtitleRatio.toFixed(2)}:1 | ${passHeroSubtitle ? 'PASS (>= 7:1)' : 'FAIL'}`);

// Honest by Design hover row backgrounds with 85% #24262A scrim over photos
const honestPhotos = [
  { name: 'Row 01 (Home Window)', base: '#887B6C' },
  { name: 'Row 02 (Family Walk)', base: '#9FAFA0' },
  { name: 'Row 03 (City Clear)', base: '#C0D0E0' },
  { name: 'Row 04 (Forest Light)', base: '#4A583B' },
  { name: 'Row 05 (Dawn Mist)', base: '#DFB2B5' },
];

console.log('\n--- Honest By Design Row Background Overlay Audit ---');
honestPhotos.forEach(p => {
  // Scrim is dark surface #24262A at 85% alpha over photo base
  const rowEffectiveBg = blend('#24262A', p.base, 0.85);
  const rowTitleRatio = getContrast('#F2F4F1', rowEffectiveBg);
  const rowMutedRatio = getContrast('#B4B8B2', rowEffectiveBg);
  const rowNumberRatio = getContrast('#FFC928', rowEffectiveBg);

  const passTitle = rowTitleRatio >= 4.5;
  const passMuted = rowMutedRatio >= 4.5;
  const passNumber = rowNumberRatio >= 4.5;
  if (!passTitle || !passMuted || !passNumber) allPass = false;

  console.log(`${p.name} Effective BG: ${rowEffectiveBg}`);
  console.log(`  Title (#F2F4F1)   | Ratio: ${rowTitleRatio.toFixed(2)}:1 | ${passTitle ? 'PASS' : 'FAIL'}`);
  console.log(`  Text (#B4B8B2)    | Ratio: ${rowMutedRatio.toFixed(2)}:1 | ${passMuted ? 'PASS' : 'FAIL'}`);
  console.log(`  Number (#FFC928)  | Ratio: ${rowNumberRatio.toFixed(2)}:1 | ${passNumber ? 'PASS' : 'FAIL'}`);
});

// Closing CTA Banner: #24262A at 85% alpha over #1B3540 base
const ctaEffectiveBg = blend('#24262A', '#1B3540', 0.85);
const ctaHeadlineRatio = getContrast('#F2F4F1', ctaEffectiveBg);
const ctaMutedRatio = getContrast('#B4B8B2', ctaEffectiveBg);

const passCtaHeadline = ctaHeadlineRatio >= 4.5;
const passCtaMuted = ctaMutedRatio >= 4.5;
if (!passCtaHeadline || !passCtaMuted) allPass = false;

console.log(`\nClosing CTA Banner Effective BG: ${ctaEffectiveBg}`);
console.log(`  Headline (#F2F4F1) | Ratio: ${ctaHeadlineRatio.toFixed(2)}:1 | ${passCtaHeadline ? 'PASS' : 'FAIL'}`);
console.log(`  Muted (#B4B8B2)    | Ratio: ${ctaMutedRatio.toFixed(2)}:1 | ${passCtaMuted ? 'PASS' : 'FAIL'}`);

// Winter Mornings Section (#why-this-matters): smog-city video base tone #8A98A8
// Graphite scrim is #1C1D20 at 82% alpha over smog-city background
const winterEffectiveBg = blend('#1C1D20', '#8A98A8', 0.82);
const winterHeadlineRatio = getContrast('#F2F4F1', winterEffectiveBg);
const winterMutedRatio = getContrast('#B4B8B2', winterEffectiveBg);

const passWinterHeadline = winterHeadlineRatio >= 4.5;
const passWinterMuted = winterMutedRatio >= 4.5;
if (!passWinterHeadline || !passWinterMuted) allPass = false;

console.log(`\nWinter Mornings (#why-this-matters) Effective BG: ${winterEffectiveBg}`);
console.log(`  Headline (#F2F4F1 on Scrim) | Ratio: ${winterHeadlineRatio.toFixed(2)}:1 | ${passWinterHeadline ? 'PASS (WCAG AA)' : 'FAIL'}`);
console.log(`  Muted (#B4B8B2 on Scrim)    | Ratio: ${winterMutedRatio.toFixed(2)}:1 | ${passWinterMuted ? 'PASS (WCAG AA)' : 'FAIL'}`);

console.log('\nOverall Hero & Overlay Contrast Status: ' + (allPass ? 'ALL PAIRS PASS WCAG AA' : 'FAILED'));
process.exit(allPass ? 0 : 1);
