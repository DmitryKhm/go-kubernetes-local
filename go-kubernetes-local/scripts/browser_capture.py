import sys, time
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.common.by import By

url, dest = sys.argv[1:3]
opts=webdriver.ChromeOptions()
for arg in ['--headless','--no-sandbox','--disable-dev-shm-usage','--window-size=1600,1000']:
    opts.add_argument(arg)
opts.binary_location='/usr/bin/chromium'
driver=webdriver.Chrome(service=Service('/usr/bin/chromedriver'),options=opts)
try:
    driver.get(url)
    WebDriverWait(driver,40).until(lambda d: d.find_element(By.TAG_NAME,'body').text.strip())
    time.sleep(12)
    driver.save_screenshot(dest)
finally:
    driver.quit()
