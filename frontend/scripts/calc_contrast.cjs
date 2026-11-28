// WCAG AA Contrast Calculation Script — Step 2F-09 (Graphite, Cloud White & Sunshine Yellow)
// Computes exact relative luminance and contrast ratios between color pairs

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

const pairs = [
  // Primary Cloud White Text (#F2F4F1) on Graphite Surfaces
  { name: 'Primary Cloud White (#F2F4F1) on Dark Page (#1C1D20)', fg: '#F2F4F1', bg: '#1C1D20', min: 4.5 },
  { name: 'Primary Cloud White (#F2F4F1) on Surface (#24262A)', fg: '#F2F4F1', bg: '#24262A', min: 4.5 },
  { name: 'Primary Cloud White (#F2F4F1) on Raised Surface (#2C2F34)', fg: '#F2F4F1', bg: '#2C2F34', min: 4.5 },
  { name: 'Primary Cloud White (#F2F4F1) on Footer (#151618)', fg: '#F2F4F1', bg: '#151618', min: 4.5 },

  // Muted Grey Text (#B4B8B2) on Graphite Surfaces
  { name: 'Muted Grey (#B4B8B2) on Dark Page (#1C1D20)', fg: '#B4B8B2', bg: '#1C1D20', min: 4.5 },
  { name: 'Muted Grey (#B4B8B2) on Surface (#24262A)', fg: '#B4B8B2', bg: '#24262A', min: 4.5 },
  { name: 'Muted Grey (#B4B8B2) on Raised Surface (#2C2F34)', fg: '#B4B8B2', bg: '#2C2F34', min: 4.5 },
  { name: 'Muted Grey (#B4B8B2) on Footer (#151618)', fg: '#B4B8B2', bg: '#151618', min: 4.5 },

  // Subtle Grey Text (#A2A6A0) on Graphite Surfaces
  { name: 'Subtle Grey (#A2A6A0) on Dark Page (#1C1D20)', fg: '#A2A6A0', bg: '#1C1D20', min: 4.5 },
  { name: 'Subtle Grey (#A2A6A0) on Surface (#24262A)', fg: '#A2A6A0', bg: '#24262A', min: 4.5 },
  { name: 'Subtle Grey (#A2A6A0) on Raised Surface (#2C2F34)', fg: '#A2A6A0', bg: '#2C2F34', min: 4.5 },

  // Liquid Primary Button States
  // Rest: Sunshine Yellow label (#FFC928) on Raised Dark Surface (#2C2F34) with yellow border
  { name: 'Primary Liquid Button (REST): Yellow (#FFC928) on Raised Surface (#2C2F34)', fg: '#FFC928', bg: '#2C2F34', min: 4.5 },
  // Filled: Dark Graphite (#1C1D20) on Sunshine Yellow (#FFC928)
  { name: 'Primary Liquid Button (FILLED): Dark Graphite (#1C1D20) on Sunshine Yellow (#FFC928)', fg: '#1C1D20', bg: '#FFC928', min: 4.5 },
  // Hover & Pressed Yellow states
  { name: 'Primary Liquid Button (HOVER): Dark Graphite (#1C1D20) on Hover Yellow (#FFD65C)', fg: '#1C1D20', bg: '#FFD65C', min: 4.5 },
  { name: 'Primary Liquid Button (PRESSED): Dark Graphite (#1C1D20) on Pressed Yellow (#E6B21F)', fg: '#1C1D20', bg: '#E6B21F', min: 4.5 },

  // Liquid Secondary Button States
  // Rest: Cloud White (#F2F4F1) on Raised Dark Surface (#2C2F34)
  { name: 'Secondary Liquid Button (REST): Cloud White (#F2F4F1) on Raised Surface (#2C2F34)', fg: '#F2F4F1', bg: '#2C2F34', min: 4.5 },
  // Filled: Dark Graphite (#1C1D20) on Cloud White (#F2F4F1)
  { name: 'Secondary Liquid Button (FILLED): Dark Graphite (#1C1D20) on Cloud White (#F2F4F1)', fg: '#1C1D20', bg: '#F2F4F1', min: 4.5 },

  // Sunshine Yellow Text (#FFC928) as Accent / Links / Badges on Dark Surfaces
  { name: 'Sunshine Yellow Accent (#FFC928) on Dark Page (#1C1D20)', fg: '#FFC928', bg: '#1C1D20', min: 4.5 },
  { name: 'Sunshine Yellow Accent (#FFC928) on Surface (#24262A)', fg: '#FFC928', bg: '#24262A', min: 4.5 },
  { name: 'Sunshine Yellow Accent (#FFC928) on Raised Surface (#2C2F34)', fg: '#FFC928', bg: '#2C2F34', min: 4.5 },

  // Light Sections (Cloud White Band #F2F4F1)
  { name: 'Light Section: Dark Graphite (#1C1D20) on Cloud White (#F2F4F1)', fg: '#1C1D20', bg: '#F2F4F1', min: 4.5 },
  { name: 'Light Section: Dark Muted Grey (#52555A) on Cloud White (#F2F4F1)', fg: '#52555A', bg: '#F2F4F1', min: 4.5 },

  // Status & Feedback Colors
  { name: 'Error Text (#FF8A8A) on Surface (#24262A)', fg: '#FF8A8A', bg: '#24262A', min: 4.5 },
  { name: 'Success Text (#6EE7B7) on Surface (#24262A)', fg: '#6EE7B7', bg: '#24262A', min: 4.5 },
];

console.log('--- WCAG AA Contrast Audit Results (Graphite, Cloud White & Sunshine Yellow) ---');
let allPass = true;

pairs.forEach(({ name, fg, bg, min }) => {
  const ratio = getContrast(fg, bg);
  const pass = ratio >= min;
  if (!pass) allPass = false;
  console.log(`${name} | Ratio: ${ratio.toFixed(2)}:1 | ${pass ? 'PASS' : 'FAIL'}`);
});

console.log('\nOverall Contrast Status: ' + (allPass ? 'ALL PAIRS PASS WCAG AA' : 'FAILED'));
process.exit(allPass ? 0 : 1);
