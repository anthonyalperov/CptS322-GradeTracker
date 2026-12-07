"""Browser smoke tests. Run against a local seeded GradeTracker server.
Requires pip install selenium pytest and Chrome installed. BASE_URL optional.
"""
import os
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

BASE_URL = os.getenv("GRADETRACKER_BASE_URL", "http://localhost:8080")

@pytest.fixture()
def browser():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    driver = webdriver.Chrome(options=options)
    yield driver
    driver.quit()

def test_student_whatif_calculator(browser):
    login_as(browser, "alice", "AliceDemo123!", "/student")
    WebDriverWait(browser, 15).until(EC.presence_of_element_located((By.ID, "student-form")))
    browser.find_element(By.ID, "student-id").send_keys("1")
    browser.find_element(By.ID, "lookup-button").click()
    WebDriverWait(browser, 15).until(EC.visibility_of_element_located((By.ID, "whatif-panel")))
    grade = browser.find_element(By.CSS_SELECTOR, '[data-grade-index="0"]')
    # The calculator uses the loaded grade records; changing projections doesn't change records.
    grade.clear()
    grade.send_keys("95")
    gpa = browser.find_element(By.ID, "whatif-gpa").text
    assert gpa != "—" and 0 <= float(gpa) <= 4
    assert browser.find_element(By.ID, "whatif-status").text.startswith("Projected term GPA")

def test_invalid_scenario_is_rejected(browser):
    login_as(browser, "alice", "AliceDemo123!", "/student")
    browser.find_element(By.ID, "student-id").send_keys("1")
    browser.find_element(By.ID, "lookup-button").click()
    WebDriverWait(browser, 15).until(EC.visibility_of_element_located((By.ID, "whatif-panel")))
    credits = browser.find_element(By.CSS_SELECTOR, '[data-credit-index="0"]')
    credits.clear()
    credits.send_keys("0")
    assert browser.find_element(By.ID, "whatif-gpa").text == "—"


def login_as(browser, username, password, destination):
    browser.get(f"{BASE_URL}/static/login.html")
    wait = WebDriverWait(browser, 15)
    wait.until(EC.visibility_of_element_located((By.ID, "username")))
    browser.find_element(By.ID, "username").send_keys(username)
    browser.find_element(By.ID, "password").send_keys(password)
    browser.find_element(By.ID, "sign-in-button").click()
    wait.until(EC.url_contains(destination))

