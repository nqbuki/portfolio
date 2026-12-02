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
driver.get("https://example.com/addition-quiz/")  # 公開用に URL を伏せています
driver.implicitly_wait(10)
sleep(2)
n = 1
while n < 193:
 try:
  target_element = driver.find_element_by_xpath('//*[@id="page3"]/div[2]/table[2]/tbody/tr/td[1]')
  a = target_element
  a = str(a.text)
  string =  a 
  characters = "+"
  s = "string"
  
  for x in range(len(characters)):
      string = string.replace(characters[x],"")

  s = string
  s1 = s[:len(s)//2]
  s2 = s[len(s)//2:]
  s1 = int(s1)
  s2 = int(s2)
  s3 = s1 +s2
  print(s3)

  #a = (a[:3])
  #b = (b[4:])
  #c = int(a) + int(b)
  pyautogui.write(f'{s3}')
  pyautogui.hotkey('enter')
 except:
  pass
