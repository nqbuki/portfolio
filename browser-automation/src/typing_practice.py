from selenium import webdriver
from time import sleep 
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support import expected_conditions
from selenium.webdriver.support.wait import WebDriverWait
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.desired_capabilities import DesiredCapabilities
from selenium.webdriver.support.select import Select
import pyautogui
import os
driver = webdriver.Chrome(executable_path='driver\chromedriver')
driver.get("https://example.com/typing-practice/")  # 公開用に URL を伏せています
driver.implicitly_wait(10)
sleep(2)
pyautogui.hotkey('enter')
n = 1
num = 1
while n < 193:
 try:
  d = driver.find_element_by_xpath('//*[@id="q_japanese"]')
  target_element = driver.find_element_by_xpath(f'//*[@id="en{num}"]')
  text = target_element
  pyautogui.write(f'{text.text}')
  c = driver.find_element_by_xpath('//*[@id="q_japanese"]')
  print (c.text)
  num = num + 1
  #if num < 50:
  #    num = num + 1
  #    print(num)
 # else:
  #    num = 1
   #   print(num)
 except:
  num = 1
  pass