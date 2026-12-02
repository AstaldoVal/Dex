// Render print HTML files to PDF (and optional PNG previews) with Playwright.
// Usage: node render.cjs out_dir file1.html [file2.html ...]
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const [outDir, ...files] = process.argv.slice(2);
  const b = await chromium.launch();
  const pg = await b.newPage();
  for (const f of files) {
    await pg.goto('file://' + path.resolve(f), { waitUntil: 'networkidle' });
    await pg.evaluate(() => document.fonts.ready);
    const name = path.basename(f, '.html').replace(/^_/, '');
    await pg.pdf({ path: path.join(outDir, name + '.pdf'), preferCSSPageSize: true, printBackground: true });
    const fonts = await pg.evaluate(() => [...document.fonts].filter(x => x.status === 'loaded').map(x => x.family + ' ' + x.weight).join(', '));
    console.log(name, '| fonts:', fonts);
  }
  await b.close();
})();
