// Capture the real local dashboards using an installed Chrome and Playwright.
const {chromium} = require('playwright');
const fs = require('fs');
const path = require('path');
(async()=>{
 const [out, start, end] = process.argv.slice(2);
 const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 try {
  const page=await browser.newPage({viewport:{width:1600,height:1000}});
  if(start !== 'alerts') {
  const range=`from=${start}&to=${end}`;
  await page.goto(`http://localhost:13000/d/analytics?orgId=1&kiosk&${range}`,{waitUntil:'domcontentloaded',timeout:20000});
  await page.waitForTimeout(8000);
  fs.writeFileSync(path.join(out,'analytics-page.txt'),await page.locator('body').innerText());
  await page.screenshot({path:path.join(out,'screenshots','16-analytics.png')});
  }
  await page.goto('http://localhost:19093/#/alerts',{waitUntil:'domcontentloaded',timeout:20000});
  await page.waitForTimeout(2000);
  await page.getByText('TooManyAnomalies',{exact:false}).first().waitFor({timeout:10000});
  await page.getByText('Expand all groups',{exact:true}).click();
  await page.waitForTimeout(500);
  fs.writeFileSync(path.join(out,'alertmanager-page.txt'),await page.locator('body').innerText());
  await page.screenshot({path:path.join(out,'screenshots','15-alerts.png')});
  console.log('Captured actual Grafana and Alertmanager pages.');
 } finally {await browser.close();}
})().catch(err=>{console.error(err);process.exit(1);});
