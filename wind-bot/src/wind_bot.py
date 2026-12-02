import json, config, config1#標準のjsonモジュールとconfig.pyの読み込み
from requests_oauthlib import OAuth1Session #OAuthのライブラリの読み込み
import pyautogui
import random
import sys, os
from time import sleep
import datetime
import schedule
import time
from ast import Pass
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
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.options import Options 
CK = config.CONSUMER_KEY
CS = config.CONSUMER_SECRET
AT = config.ACCESS_TOKEN
ATS = config.ACCESS_TOKEN_SECRET
twitter = OAuth1Session(CK, CS, AT, ATS) #認証処理
url = "https://api.twitter.com/1.1/statuses/update.json" #ツイートポストエンドポイント

options = Options()
options.add_argument('--headless')
driver = webdriver.Chrome(executable_path='driver\chromedriver')
driver.get("https://www.nhk.or.jp/kishou-saigai/city/status/01100000110700/")
driver.implicitly_wait(10)

kaze1 = 0.2
kaze2 = 1.5
kaze3 = 3.3
kaze4 = 5.4
kaze5 = 7.9
kaze6 = 10.7
kaze7 = 13.8
kaze8 = 17.1
kaze9 = 20.7
kaze10 = 24.4
kaze11 = 28.5
kaze12 = 28.5
kaze1 = float(kaze1)
kaze2 = float(kaze2)
kaze3 = float(kaze3)
kaze4 = float(kaze4)
kaze5 = float(kaze5)
kaze6 = float(kaze6)
kaze7 = float(kaze7)
kaze8 = float(kaze8)
kaze9 = float(kaze9)
kaze10 = float(kaze10)
kaze11 = float(kaze11)
kaze12 = float(kaze12)



time = driver.find_element_by_xpath('//*[@id="app"]/main/div/div[2]/div/div[4]/div/div[1]/div/div[2]/p[2]')

kion = driver.find_element_by_xpath('//*[@id="app"]/main/div/div[2]/div/div[4]/div/div[1]/div/div[1]/div[1]/span[1]')

ame = driver.find_element_by_xpath('//*[@id="app"]/main/div/div[2]/div/div[4]/div/div[1]/div/div[1]/div[2]/span[1]')

muki = driver.find_element_by_xpath('//*[@id="app"]/main/div/div[2]/div/div[4]/div/div[1]/div/div[1]/div[3]/div[2]/div[1]/span[2]')

tuyosa = driver.find_element_by_xpath('//*[@id="app"]/main/div/div[2]/div/div[4]/div/div[1]/div/div[1]/div[3]/div[2]/div[2]/span[1]')

if muki.text == '北':#
    yuki = '追い風'
    kaeri = '向かい風'
elif muki.text == '北西':
    yuki = '追い風'
    kaeri = '向かい風'
elif muki.text == '北北西':
    yuki = '追い風'
    kaeri = '向かい風'
elif muki.text == '北東':
    yuki = '横風'
    kaeri = '横風'
elif muki.text == '北北東':
    yuki = '追い風'
    kaeri = '向かい風'
elif muki.text == '西':#
    yuki = '追い風'
    kaeri = '向かい風'
elif muki.text == '西北西':
    yuki = '追い風'
    kaeri = '向かい風'
elif muki.text == '西南西':
    yuki = '追い風'
    kaeri = '向かい風'
elif muki.text == '南':#
    yuki = '向かい風'
    kaeri = '追い風'
elif muki.text == '南南西':
    yuki = '向かい風'
    kaeri = '追い風'
elif muki.text == '南西':
    yuki = '横風'
    kaeri = '横風'
elif muki.text == '南南東':
    yuki = '向かい風'
    kaeri = '追い風'
elif muki.text == '南東':
    yuki = '向かい風'
    kaeri = '追い風'
elif muki.text == '東':#
    yuki = '向かい風'
    kaeri = '追い風'
elif muki.text == '東南東':
    yuki = '向かい風'
    kaeri = '追い風'
elif muki.text == '東北東':
    yuki = '向かい風'
    kaeri = '追い風'

if float(tuyosa.text) <= kaze1:
    komennto = 'ほぼ無風です'
elif float(tuyosa.text) <= kaze2:
    komennto = '風向きが分かるか分からない程度です'
elif float(tuyosa.text) <= kaze3:
    komennto = '顔に風を感じます'
elif float(tuyosa.text) <= kaze4:
    komennto = '木の葉や小枝が揺れます'
elif float(tuyosa.text) <= kaze5:
    komennto = '砂ぼこりが立ったり、小さなゴミや落ち葉が宙に舞います'
elif float(tuyosa.text) <= kaze6:
    komennto = '小さな木が揺れ始めます'
elif float(tuyosa.text) <= kaze7:
    komennto = '大きな枝が動き、電線がうなり、傘をさすのが困難になります'
elif float(tuyosa.text) <= kaze8:
    komennto = '木全体がゆれ、風に向かって歩くのが困難になります'
elif float(tuyosa.text) <= kaze9:
    komennto = '木の枝が折れ、立っているのが困難になります'
elif float(tuyosa.text) <= kaze10:
    komennto = '簡単な構造物が倒壊します'
elif float(tuyosa.text) <= kaze11:
    komennto = '立木が倒れ、かなりの被害が生じます'
elif float(tuyosa.text) >= kaze12:
    komennto = '被害が甚大です'

print (time.text)
print (kion.text+'℃')
print ('現在の降水量'+ame.text+'mm/h')
print (muki.text)
print (tuyosa.text+'m/s')
print('今から家を出るなら'+yuki)
print('今から学校を出るなら'+kaeri)
print(komennto)
nowtime = time.text
nowkion = kion.text
nowame = ame.text
nowmuki = muki.text
nowtuyosa = tuyosa.text



driver.execute_script("window.open()")

driver.switch_to.window(driver.window_handles[1])

driver.get("https://www.nhk.or.jp/kishou-saigai/city/weather/01100000110700/")
driver.implicitly_wait(10)

kousui = driver.find_element_by_xpath('//*[@id="app"]/main/div/div[2]/div/div[4]/div/div[1]/div[1]/table/tr/td[1]/div[3]/div[2]/span[1]')

saikou = driver.find_element_by_xpath('//*[@id="app"]/main/div/div[2]/div/div[4]/div/div[1]/div[1]/table/tr/td[1]/div[3]/div[1]/div[1]/span[1]/span[1]')

saitei = driver.find_element_by_xpath('//*[@id="app"]/main/div/div[2]/div/div[4]/div/div[1]/div[1]/table/tr/td[1]/div[3]/div[1]/div[2]/span[1]/span[1]')


print ('今日の最高気温'+saikou.text+'℃')
print ('今日の最低気温'+saitei.text+'℃')
print ('今日の降水確率'+kousui.text+'%')
nowsaikou = saikou.text
nowsaitei = saitei.text
nowkousui = kousui.text


  
f = open(f'風\{nowtime}.txt', 'a', encoding='UTF-8')
#f.write(f'今日の最高気温{nowsaikou}℃\n')
#f.write(f'今日の最低気温{nowsaitei}℃\n')
#f.write(f'今日の降水確率{nowkousui}%\n')
#f.write(f'----------------------------------------\n')
f.write(f'{nowtime}\n')
f.write(f'{nowmuki}　')
f.write(f'{nowtuyosa}m/s\n')
f.write(f'今から家を出るなら{yuki}\n')
f.write(f'今から学校を出るなら{kaeri}\n')
f.write(f'{komennto}\n')
f.write(f'{nowkion}℃')
f.write(f'降水量{nowame}mm/h\n')

f.close()

f = open(f'風\{nowtime}.txt', 'r', encoding='UTF-8')
  
data = f.read()
print(data)
params = {"status" : data}
res = twitter.post(url, params = params) #post送信
if res.status_code == 200: #正常投稿出来た場合
      print("ツイートが完了しました")
      print('*******************************************')
else:
      print("ツイートに失敗しました")
      print('*******************************************')     
driver.quit()
f.close()