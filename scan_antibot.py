#!/usr/bin/env python3
"""
Semrush Domain Overview Scraper (CLI)
=====================================
Mengambil metrik SEO dari halaman Domain Overview di Semrush
menggunakan undetected-chromedriver untuk bypass proteksi bot.
Mendukung auto-login dengan email & password.
"""

import sys
import time
import random
import re
import re
import os
import argparse
try:
    import undetected_chromedriver as uc
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.common.exceptions import (
        TimeoutException,
        NoSuchElementException,
        WebDriverException,
    )
    from colorama import init, Fore, Style
except ImportError as e:
    print(f"[X] Modul tidak ditemukan: {e}")
    print("    Jalankan: pip install -r requirements.txt")
    sys.exit(1)

# ── Inisialisasi colorama untuk Windows ──────────────────────────────────────
init(autoreset=True)

# ── Patch Chrome.__del__ agar tidak error di Windows ────────────────────────
# Mengatasi: OSError: [WinError 6] The handle is invalid
_original_del = uc.Chrome.__del__
def _patched_del(self):
    try:
        _original_del(self)
    except OSError:
        pass
    except Exception:
        pass
uc.Chrome.__del__ = _patched_del

# ── Konstanta ────────────────────────────────────────────────────────────────
SEMRUSH_LOGIN_URL = "https://www.semrush.com/login/"
SEMRUSH_URL = "https://www.semrush.com/analytics/overview/?q={domain}"
PAGE_LOAD_TIMEOUT = 30          # detik, batas waktu muat halaman
ELEMENT_WAIT_TIMEOUT = 15       # detik, batas tunggu elemen muncul

# ── Kredensial Semrush ───────────────────────────────────────────────────────
SEMRUSH_EMAIL = "kamarharam@foodroyal.tech"
SEMRUSH_PASSWORD = '2lb,H\u00a3opb8usdM+i7Y"FYef2XvntmPO6KMT7fu*U*(QO=e-R83'
HUMAN_DELAY = (1.5, 3.0)        # jeda acak mirip manusia (detik)

BANNER = f"""
{Fore.CYAN}{'=' * 60}
   ╔═╗╔═╗╔╦╗ ╔═╗  ╔═╗╔═╗╦═╗╔═╗╔═╗╔═╗╦═╗
   ╚═╗║╣ ║║║ ╚═╗  ╚═╗║  ╠╦╝╠═╣╠═╝║╣ ╠╦╝
   ╚═╝╚═╝╩ ╩ ╚═╝  ╚═╝╚═╝╩╚═╩ ╩╩  ╚═╝╩╚═
{'=' * 60}{Style.RESET_ALL}
{Fore.WHITE}   Domain Scraper — Anti-Bot Edition{Style.RESET_ALL}
{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}
"""

SEPARATOR_THICK = f"{Fore.CYAN}{'=' * 60}{Style.RESET_ALL}"
SEPARATOR_THIN = f"{Fore.CYAN}{'-' * 60}{Style.RESET_ALL}"


# ── Helper: tampilan CLI ────────────────────────────────────────────────────
def info(msg):
    print(f"  {Fore.YELLOW}[*]{Style.RESET_ALL} {msg}")


def success(msg):
    print(f"  {Fore.GREEN}[✔]{Style.RESET_ALL} {msg}")


def error(msg):
    print(f"  {Fore.RED}[X]{Style.RESET_ALL} {msg}")


def warn(msg):
    print(f"  {Fore.MAGENTA}[!]{Style.RESET_ALL} {msg}")


def prompt(msg):
    return input(f"  {Fore.CYAN}[?]{Style.RESET_ALL} {msg}")




def print_metric(label, value, indent=6):
    padding = " " * indent
    print(f"{padding}{Fore.WHITE}{label:<25}{Style.RESET_ALL}: {Fore.GREEN}{value}{Style.RESET_ALL}")


# ── Validasi domain ─────────────────────────────────────────────────────────
def validate_domain(domain: str) -> str | None:
    """Validasi & bersihkan input domain."""
    domain = domain.strip().lower()
    # Hapus protokol jika ada
    domain = re.sub(r"^https?://", "", domain)
    # Hapus trailing slash
    domain = domain.rstrip("/")
    if not domain:
        return None
    # Cek pola domain sederhana
    pattern = r"^[a-z0-9]([a-z0-9\-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9\-]*[a-z0-9])?)+$"
    if not re.match(pattern, domain):
        return None
    return domain


# ── Setup Chrome (undetected) ───────────────────────────────────────────────
def create_driver(headless: bool = False) -> uc.Chrome:
    """Buat instance Chrome dengan stealth mode."""
    options = uc.ChromeOptions()

    # ── Stealth flags ───────────────────────────────────────────────────
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-infobars")
    options.add_argument("--disable-popup-blocking")
    options.add_argument("--disable-notifications")
    options.add_argument("--no-first-run")
    options.add_argument("--no-default-browser-check")

    # Ukuran jendela realistis
    options.add_argument("--window-size=1366,768")

    # Bahasa & lokasi
    options.add_argument("--lang=en-US")

    # Nonaktifkan logging berlebihan
    options.add_argument("--log-level=3")
    # Jalankan non-headless (headless lebih mudah terdeteksi)
    # Untuk headless, uncomment baris berikut (risiko lebih tinggi terdeteksi):
    if headless:
        options.add_argument("--headless=new")
        # Flag ekstra untuk VPS Linux (misal tidak ada display manager)
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")

    driver = uc.Chrome(options=options, use_subprocess=True, version_main=145)
    driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)

    return driver


# ── Deteksi captcha / blokir (yang sebenarnya, bukan login page) ────────────
def check_for_block(driver) -> bool:
    """
    Periksa apakah halaman menampilkan captcha atau blokir bot.
    TIDAK mendeteksi halaman login biasa sebagai blokir.
    """
    current_url = driver.current_url.lower()

    # Halaman login bukan blokir — itu redirect normal
    if "/login" in current_url or "/sso/" in current_url:
        return False

    block_indicators_title = [
        "just a moment",
        "access denied",
        "blocked",
        "attention required",
    ]
    block_indicators_source = [
        "cf-browser-verification",
        "challenge-running",
        "challenge-platform",
        "datadome-captcha",
        "geo.captcha-delivery.com",
        "interstitial-wrapper",
    ]

    title_lower = driver.title.lower()
    for indicator in block_indicators_title:
        if indicator in title_lower:
            return True

    # Cek source HANYA untuk elemen blokir spesifik (bukan kata umum)
    try:
        page_source_lower = driver.page_source.lower()
        for indicator in block_indicators_source:
            if indicator in page_source_lower:
                return True
    except Exception:
        pass

    return False


# ── Login ke Semrush ────────────────────────────────────────────────────────
def login_semrush(driver, email: str, password: str) -> bool:
    """
    Login ke Semrush menggunakan email & password.
    Mengembalikan True jika berhasil, False jika gagal.
    """
    info("Navigasi ke halaman login Semrush...")
    driver.get(SEMRUSH_LOGIN_URL)
    time.sleep(random.uniform(2.0, 4.0))

    # ── Cek apakah ada blokir di halaman login ──────────────────────────
    if check_for_block(driver):
        warn("Terdeteksi proteksi bot di halaman login!")
        info("Menunggu 15 detik untuk penyelesaian manual...")
        time.sleep(15)
        if check_for_block(driver):
            return False

    # ── Cari & isi field email ──────────────────────────────────────────
    info("Mengisi email...")
    email_selectors = [
        (By.CSS_SELECTOR, "input[type='email']"),
        (By.CSS_SELECTOR, "input[name='email']"),
        (By.CSS_SELECTOR, "#email"),
        (By.XPATH, "//input[@type='email']"),
        (By.XPATH, "//input[contains(@placeholder,'email') or contains(@placeholder,'Email')]"),
        (By.XPATH, "//input[contains(@name,'email')]"),
        (By.XPATH, "//input[contains(@data-test,'email')]"),
    ]

    email_field = None
    for by, selector in email_selectors:
        try:
            email_field = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((by, selector))
            )
            if email_field:
                break
        except (TimeoutException, NoSuchElementException):
            continue

    if email_field is None:
        error("Tidak dapat menemukan field email di halaman login.")
        return False

    email_field.clear()
    # Ketik perlahan seperti manusia
    for char in email:
        email_field.send_keys(char)
        time.sleep(random.uniform(0.03, 0.1))

    time.sleep(random.uniform(0.5, 1.0))

    # ── Cari & isi field password ───────────────────────────────────────
    info("Mengisi password...")
    password_selectors = [
        (By.CSS_SELECTOR, "input[type='password']"),
        (By.CSS_SELECTOR, "input[name='password']"),
        (By.CSS_SELECTOR, "#password"),
        (By.XPATH, "//input[@type='password']"),
        (By.XPATH, "//input[contains(@name,'password')]"),
        (By.XPATH, "//input[contains(@data-test,'password')]"),
    ]

    password_field = None
    for by, selector in password_selectors:
        try:
            password_field = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((by, selector))
            )
            if password_field:
                break
        except (TimeoutException, NoSuchElementException):
            continue

    if password_field is None:
        error("Tidak dapat menemukan field password di halaman login.")
        return False

    password_field.clear()
    for char in password:
        password_field.send_keys(char)
        time.sleep(random.uniform(0.03, 0.1))

    time.sleep(random.uniform(0.5, 1.0))

    # ── Klik tombol login ──────────────────────────────────────────────
    info("Klik tombol login...")
    login_btn_selectors = [
        (By.CSS_SELECTOR, "button[type='submit']"),
        (By.CSS_SELECTOR, "[data-test='login-submit']"),
        (By.XPATH, "//button[@type='submit']"),
        (By.XPATH, "//button[contains(text(),'Log in') or contains(text(),'Sign in') or contains(text(),'Login')]"),
        (By.XPATH, "//button[contains(@data-test,'submit')]"),
        (By.XPATH, "//input[@type='submit']"),
    ]

    login_btn = None
    for by, selector in login_btn_selectors:
        try:
            login_btn = WebDriverWait(driver, 5).until(
                EC.element_to_be_clickable((by, selector))
            )
            if login_btn:
                break
        except (TimeoutException, NoSuchElementException):
            continue

    if login_btn is None:
        error("Tidak dapat menemukan tombol login.")
        return False

    login_btn.click()

    # ── Tunggu proses login selesai ────────────────────────────────────
    info("Menunggu proses login...")
    time.sleep(random.uniform(4.0, 6.0))

    # Cek apakah masih di halaman login (berarti gagal)
    current_url = driver.current_url.lower()
    if "/login" in current_url or "/sso/" in current_url:
        # Cek apakah ada pesan error
        try:
            error_msgs = driver.find_elements(By.CSS_SELECTOR, "[class*='error'], [class*='alert'], [role='alert']")
            for msg in error_msgs:
                text = msg.text.strip()
                if text:
                    error(f"Login gagal: {text}")
                    return False
        except Exception:
            pass
        error("Login gagal. Periksa email dan password Anda.")
        return False

    success("Login berhasil!")
    return True


# ── Cek apakah sudah login ──────────────────────────────────────────────────
def is_logged_in(driver) -> bool:
    """Cek apakah sudah login ke Semrush berdasarkan URL redirect."""
    current_url = driver.current_url.lower()
    # Jika redirect ke login, berarti belum login
    if "/login" in current_url or "/sso/" in current_url:
        return False
    return True


# ── Ekstraksi metrik ────────────────────────────────────────────────────────
# Class container utama dari Semrush Domain Overview
SEMRUSH_CONTAINER_CLASS = "___SBody_14xcf_gg_"

# Daftar metrik yang ingin diambil (label persis seperti di halaman Semrush)
METRIC_LABELS = [
    "Authority Score",
    "Organic traffic",
    "Paid traffic",
    "Ref. Domains",
    "Organic keywords",
    "Paid keywords",
    "Backlinks",
]

# JavaScript yang dieksekusi di browser untuk ekstrak metrik secara akurat
JS_EXTRACT_METRIC = """
function extractMetric(label) {
    // Cari semua span/elemen yang mengandung teks label
    var allElements = document.querySelectorAll('span, div, p, a, h1, h2, h3, h4');
    var labelEl = null;

    for (var i = 0; i < allElements.length; i++) {
        var el = allElements[i];
        // Cari elemen yang teksnya PERSIS sama dengan label (bukan children)
        var directText = '';
        for (var j = 0; j < el.childNodes.length; j++) {
            if (el.childNodes[j].nodeType === 3) { // TEXT_NODE
                directText += el.childNodes[j].textContent.trim();
            }
        }
        // Juga cek innerText jika direct text kosong
        var fullText = directText || el.innerText.trim();

        if (fullText === label) {
            labelEl = el;
            break;
        }
    }

    if (!labelEl) return 'N/A';

    // Naik ke parent container (cari div terdekat yang berisi angka + label)
    // Coba naik beberapa level untuk menemukan card/widget container
    var container = labelEl;
    var value = null;

    for (var level = 0; level < 6; level++) {
        container = container.parentElement;
        if (!container) break;

        // Cari semua span di dalam container ini
        var spans = container.querySelectorAll('span');
        for (var k = 0; k < spans.length; k++) {
            var spanText = spans[k].innerText.trim();

            // Skip jika ini adalah label itu sendiri
            if (spanText === label) continue;

            // Skip jika kosong
            if (!spanText) continue;

            // Skip jika ini label metrik lain
            var otherLabels = ['Authority Score','Organic traffic','Paid traffic',
                              'Ref. Domains','Organic keywords','Paid keywords','Backlinks'];
            var isOtherLabel = false;
            for (var m = 0; m < otherLabels.length; m++) {
                if (spanText === otherLabels[m]) { isOtherLabel = true; break; }
            }
            if (isOtherLabel) continue;

            // Cek apakah ini terlihat seperti angka/nilai
            // (mengandung digit, bisa punya koma, titik, K, M, B, %)
            if (/[0-9]/.test(spanText) && spanText.length <= 20) {
                return spanText;
            }
        }

        // Jika container sudah cukup besar (punya banyak children), berhenti naik
        if (container.querySelectorAll('span').length > 30) break;
    }

    return 'N/A';
}

return extractMetric(arguments[0]);
"""


def scrape_metrics(driver) -> dict:
    """
    Ekstrak semua metrik SEO dari halaman Domain Overview Semrush.
    Menggunakan JavaScript untuk parsing DOM secara akurat.
    """
    metrics = {}

    # Tunggu container utama muncul
    info("Menunggu container data Semrush dimuat...")
    try:
        WebDriverWait(driver, ELEMENT_WAIT_TIMEOUT).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, f"[class*='{SEMRUSH_CONTAINER_CLASS}']")
            )
        )
        success("Container data ditemukan!")
    except TimeoutException:
        warn("Container utama tidak ditemukan, mencoba ekstrak dengan fallback...")

    # Jeda sebentar agar semua data terrender
    time.sleep(2)
    print()

    # Ekstrak setiap metrik via JavaScript
    for label in METRIC_LABELS:
        info(f"Mengekstrak {label}...")
        try:
            result = driver.execute_script(JS_EXTRACT_METRIC, label)
            metrics[label] = result if result else "N/A"
        except Exception as e:
            warn(f"  Gagal: {e}")
            metrics[label] = "N/A"

    return metrics


# ── Tampilkan hasil ─────────────────────────────────────────────────────────
def display_results(domain: str, metrics: dict):
    """Cetak hasil scraping dalam format rapi."""
    print()
    print(SEPARATOR_THICK)
    print(f"  {Fore.GREEN}[✔] BERHASIL MENDAPATKAN DATA!{Style.RESET_ALL}")
    print(SEPARATOR_THICK)
    print()
    print(f"      {Fore.CYAN}Domain:{Style.RESET_ALL}  {Fore.WHITE}{domain}{Style.RESET_ALL}")
    print()
    print(SEPARATOR_THIN)
    print(f"      {Fore.CYAN}{'METRIK SEO':^48}{Style.RESET_ALL}")
    print(SEPARATOR_THIN)
    print()

    for label, value in metrics.items():
        print_metric(label, value)

    print()
    print(SEPARATOR_THICK)
    print()


# ── File paths ──────────────────────────────────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_FILE = os.path.join(SCRIPT_DIR, "datadomain.txt")
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "hasil_domain.txt")
OUTPUT_FILE_TOP = os.path.join(SCRIPT_DIR, "hasil_da_top.txt")
DA_THRESHOLD = 10  # Authority Score minimum untuk masuk hasil_da_top.txt


def load_domains(filepath: str) -> list[str]:
    """Baca daftar domain dari file teks (satu domain per baris)."""
    if not os.path.exists(filepath):
        error(f"File tidak ditemukan: {filepath}")
        return []

    domains = []
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            raw = line.strip()
            if not raw or raw.startswith("#"):
                continue  # skip baris kosong dan komentar
            domain = validate_domain(raw)
            if domain:
                domains.append(domain)
            else:
                warn(f"Domain tidak valid, dilewati: {raw}")

    return domains


def save_results(filepath: str, all_results: list[dict], quiet: bool = False):
    """Simpan semua hasil scraping ke file teks."""
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("=" * 60 + "\n")
        f.write("   SEMRUSH DOMAIN OVERVIEW — HASIL SCRAPING\n")
        f.write(f"   Tanggal: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("=" * 60 + "\n\n")

        for i, result in enumerate(all_results, 1):
            domain = result["domain"]
            status = result["status"]
            metrics = result.get("metrics", {})

            f.write(f"[{i}] Domain: {domain}\n")
            f.write(f"    Status: {status}\n")

            if metrics:
                f.write("-" * 40 + "\n")
                for label, value in metrics.items():
                    f.write(f"    {label:<25}: {value}\n")

            f.write("=" * 60 + "\n\n")

    if not quiet:
        success(f"Hasil disimpan ke: {Fore.WHITE}{filepath}{Style.RESET_ALL}")


def save_top_results(filepath: str, all_results: list[dict], threshold: int = 10, quiet: bool = False):
    """Simpan hanya domain dengan Authority Score > threshold."""
    top_results = []
    for result in all_results:
        if result["status"] != "BERHASIL":
            continue
        as_value = result.get("metrics", {}).get("Authority Score", "N/A")
        # Ekstrak angka dari string (bisa ada karakter non-digit)
        try:
            numeric = int(re.sub(r'[^0-9]', '', str(as_value)))
            if numeric > threshold:
                top_results.append((result, numeric))
        except (ValueError, TypeError):
            continue

    with open(filepath, "w", encoding="utf-8") as f:
        f.write("=" * 60 + "\n")
        f.write(f"   DOMAIN DENGAN AUTHORITY SCORE > {threshold}\n")
        f.write(f"   Tanggal: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"   Total: {len(top_results)} domain\n")
        f.write("=" * 60 + "\n\n")

        for i, (result, score) in enumerate(top_results, 1):
            domain = result["domain"]
            metrics = result.get("metrics", {})

            f.write(f"[{i}] Domain: {domain}  (AS: {score})\n")
            f.write("-" * 40 + "\n")
            for label, value in metrics.items():
                f.write(f"    {label:<25}: {value}\n")
            f.write("=" * 60 + "\n\n")

    if not quiet:
        success(f"Hasil DA top disimpan ke: {Fore.WHITE}{filepath}{Style.RESET_ALL}")
        info(f"Domain dengan AS > {threshold}: {Fore.GREEN}{len(top_results)}{Style.RESET_ALL} dari {len(all_results)} total")


def scrape_single_domain(driver, domain: str, email: str, password: str) -> dict:
    """
    Scrape satu domain. Mengembalikan dict dengan domain, status, dan metrics.
    """
    result = {"domain": domain, "status": "GAGAL", "metrics": {}}

    try:
        target_url = SEMRUSH_URL.format(domain=domain)
        info(f"Navigasi ke Domain Overview: {Fore.WHITE}{domain}{Style.RESET_ALL}")
        driver.get(target_url)

        # Jeda agar halaman termuat sempurna
        time.sleep(random.uniform(3.0, 5.0))

        # ── Cek blokir ─────────────────────────────────────────────────
        if check_for_block(driver):
            warn("Terdeteksi proteksi bot / captcha!")
            info("Menunggu 15 detik untuk penyelesaian manual (jika visible)...")
            time.sleep(15)

            if check_for_block(driver):
                error("Gagal melewati proteksi bot.")
                result["status"] = "BLOCKED"
                return result

        # Cek apakah masih terlogin
        if not is_logged_in(driver):
            warn("Sesi login expired, mencoba login ulang...")
            login_ok = login_semrush(driver, email, password)
            if not login_ok:
                error("Login ulang gagal.")
                result["status"] = "LOGIN_FAILED"
                return result
            driver.get(target_url)
            time.sleep(random.uniform(3.0, 5.0))

        # ── Tunggu konten utama ─────────────────────────────────────────
        info("Menunggu konten halaman dimuat...")
        try:
            WebDriverWait(driver, ELEMENT_WAIT_TIMEOUT).until(
                lambda d: d.execute_script("return document.readyState") == "complete"
            )
        except TimeoutException:
            warn("Halaman tidak sepenuhnya termuat, mencoba ekstrak data...")

        # Jeda manusia sebelum parsing
        time.sleep(random.uniform(*HUMAN_DELAY))

        # ── Ekstrak data ────────────────────────────────────────────────
        info("Mulai ekstraksi data metrik...")
        print()
        metrics = scrape_metrics(driver)

        # ── Cek apakah ada data ─────────────────────────────────────────
        valid_count = sum(1 for v in metrics.values() if v != "N/A")
        if valid_count == 0:
            error("Gagal mengekstrak data apapun.")
            result["status"] = "NO_DATA"
            return result

        result["status"] = "BERHASIL"
        result["metrics"] = metrics

        # Tampilkan di terminal
        display_results(domain, metrics)

    except Exception as e:
        error(f"Error saat scrape {domain}: {e}")
        result["status"] = f"ERROR: {e}"

    return result


# ── Main ────────────────────────────────────────────────────────────────────
def main():
    print(BANNER)

    # ── Kredensial (hardcoded) ──────────────────────────────────────────
    email = SEMRUSH_EMAIL
    password = SEMRUSH_PASSWORD
    info(f"Akun: {Fore.WHITE}{email}{Style.RESET_ALL}")
    print()

    # ── Baca domain dari file ──────────────────────────────────────────
    print(SEPARATOR_THIN)
    print(f"  {Fore.WHITE}  Memuat Daftar Domain{Style.RESET_ALL}")
    print(SEPARATOR_THIN)
    print()

    info(f"Membaca file: {Fore.WHITE}{INPUT_FILE}{Style.RESET_ALL}")
    domains = load_domains(INPUT_FILE)

    if not domains:
        error("Tidak ada domain valid di file datadomain.txt!")
        sys.exit(1)

    success(f"Ditemukan {Fore.WHITE}{len(domains)}{Style.RESET_ALL} domain untuk dicek:")
    for i, d in enumerate(domains, 1):
        print(f"      {Fore.CYAN}{i}.{Style.RESET_ALL} {d}")
    print()

    # ── Parsing Argumen CLI ─────────────────────────────────────────────
    parser = argparse.ArgumentParser(description="Semrush Domain Overview Scraper")
    parser.add_argument("--headless", action="store_true", help="Jalankan Chrome di mode headless (tanpa GUI, cocok untuk VPS)")
    args = parser.parse_args()

    # ── Buka browser ────────────────────────────────────────────────────
    driver = None
    all_results = []
    try:
        info("Menyiapkan browser (stealth mode)...")
        if args.headless:
            warn("Mode HEADLESS aktif! Risiko terdeteksi bot lebih tinggi.")
        driver = create_driver(headless=args.headless)

        # Jeda acak sebelum navigasi
        time.sleep(random.uniform(*HUMAN_DELAY))

        # ── Step 1: Login (sekali saja) ────────────────────────────────
        login_ok = login_semrush(driver, email, password)
        if not login_ok:
            error("Proses login gagal. Tidak dapat melanjutkan scraping.")
            return

        time.sleep(random.uniform(*HUMAN_DELAY))

        # ── Step 2: Loop setiap domain ─────────────────────────────────
        for idx, domain in enumerate(domains, 1):
            print()
            print(SEPARATOR_THICK)
            print(f"  {Fore.CYAN}[{idx}/{len(domains)}]{Style.RESET_ALL} "
                  f"Mengecek: {Fore.WHITE}{domain}{Style.RESET_ALL}")
            print(SEPARATOR_THICK)
            print()

            result = scrape_single_domain(driver, domain, email, password)
            all_results.append(result)

            # Simpan hasil sementara langsung ke file (real-time)
            save_results(OUTPUT_FILE, all_results, quiet=True)
            save_top_results(OUTPUT_FILE_TOP, all_results, DA_THRESHOLD, quiet=True)

            # Jeda antar domain agar tidak terdeteksi bot
            if idx < len(domains):
                delay = random.uniform(3.0, 6.0)
                info(f"Menunggu {delay:.1f} detik sebelum domain berikutnya...")
                time.sleep(delay)

        # ── Step 3: Simpan hasil ke file ───────────────────────────────
        print()
        print(SEPARATOR_THICK)
        print(f"  {Fore.GREEN}  SEMUA DOMAIN SELESAI DICEK{Style.RESET_ALL}")
        print(SEPARATOR_THICK)
        print()

        # Ringkasan
        berhasil = sum(1 for r in all_results if r["status"] == "BERHASIL")
        gagal = len(all_results) - berhasil
        info(f"Total: {Fore.WHITE}{len(all_results)}{Style.RESET_ALL} domain | "
             f"Berhasil: {Fore.GREEN}{berhasil}{Style.RESET_ALL} | "
             f"Gagal: {Fore.RED}{gagal}{Style.RESET_ALL}")
        print()

        save_results(OUTPUT_FILE, all_results)
        save_top_results(OUTPUT_FILE_TOP, all_results, DA_THRESHOLD)

    except WebDriverException as e:
        error(f"Kesalahan WebDriver: {e.msg if hasattr(e, 'msg') else str(e)}")
        warn("Pastikan Google Chrome terinstall dan koneksi internet stabil.")
    except KeyboardInterrupt:
        print()
        warn("Dibatalkan oleh pengguna.")
        # Simpan hasil yang sudah ada
        if all_results:
            save_results(OUTPUT_FILE, all_results)
    except Exception as e:
        error(f"Kesalahan tidak terduga: {e}")
    finally:
        # ── Logout dari Semrush ─────────────────────────────────────────
        if driver:
            try:
                info("Logout dari akun Semrush...")
                driver.get("https://www.semrush.com/logout")
                time.sleep(random.uniform(2.0, 3.0))
                success("Berhasil logout dari Semrush.")
            except Exception:
                warn("Gagal logout, melanjutkan penutupan browser...")

            try:
                driver.quit()
            except OSError:
                pass
            except Exception:
                pass
        info("Sesi selesai.")
        print()


if __name__ == "__main__":
    main()

