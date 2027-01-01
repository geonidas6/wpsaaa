#!/usr/bin/env python3
"""Review a private tenant in one browser context so the preview cookie survives."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


WORK = Path("/work")
SHOTS = WORK / "reviews"
TOOL = WORK / "site_tool.py"


def site_tool(*args: str) -> str:
    result = subprocess.run([sys.executable, str(TOOL), *args], text=True, capture_output=True, timeout=90, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[:300] or result.stdout.strip()[:300] or "WordPress tool failed")
    return result.stdout.strip()


def inventory() -> dict:
    code = r'''$pages=[];foreach(get_posts(['post_type'=>'page','post_status'=>'publish','posts_per_page'=>30,'orderby'=>'menu_order title']) as $p){$pages[]=['id'=>$p->ID,'slug'=>$p->post_name,'title'=>$p->post_title];}
$products=get_posts(['post_type'=>'product','post_status'=>'publish','posts_per_page'=>100,'fields'=>'ids']);
$photos=0;foreach($products as $id){if(has_post_thumbnail($id)){$photos++;}}
echo wp_json_encode(['pages'=>$pages,'front'=>(int)get_option('page_on_front'),'shop'=>(int)get_option('woocommerce_shop_page_id'),'cart'=>(int)get_option('woocommerce_cart_page_id'),'checkout'=>(int)get_option('woocommerce_checkout_page_id'),'account'=>(int)get_option('woocommerce_myaccount_page_id'),'theme'=>get_option('template'),'woocommerce'=>class_exists('WooCommerce'),'products'=>count($products),'product_photos'=>$photos]);'''
    return json.loads(site_tool("wp", "eval", code))


def review() -> dict:
    data = inventory()
    ticket = site_tool("preview")
    origin = f"{urlsplit(ticket).scheme}://{urlsplit(ticket).netloc}"
    SHOTS.mkdir(parents=True, exist_ok=True)
    issues = []
    if data["theme"] == "ipsum":
        issues.append("Le thème de démarrage Ipsum est encore actif et laisse une présentation WordPress générique.")
    if any(page["slug"] == "sample-page" for page in data["pages"]):
        issues.append("La page WordPress « Sample Page » est encore publiée.")
    if data["woocommerce"] and data["products"] and not data["product_photos"]:
        issues.append("Les produits WooCommerce publiés n'ont aucune photo.")
    paths = ["/"] + ["/" + page["slug"].strip("/") + "/" for page in data["pages"] if page["id"] != data["front"]]
    paths = list(dict.fromkeys(paths))[:16]
    system_paths = {"/" + page["slug"].strip("/") + "/" for page in data["pages"]
                    if page["id"] in {data["cart"], data["checkout"], data["account"]}}
    pages = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--disable-dev-shm-usage"])
        context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        page = context.new_page()
        first = page.goto(ticket, wait_until="domcontentloaded", timeout=30000)
        if not first or first.status >= 400 or "Aperçu privé" in page.title():
            browser.close()
            return {"issues": ["L'aperçu privé n'est pas accessible dans Chromium."], "pages": [], "screenshots": []}
        shots = []
        for path in paths:
            for width in ((1440, 390, 320) if path == "/" else (1440, 390)):
                page.set_viewport_size({"width": width, "height": 900})
                response = page.goto(origin + path, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(400)
                safe = re.sub(r"[^a-z0-9-]", "-", path.strip("/") or "accueil")[:60]
                shot = SHOTS / f"{safe}-{width}.png"
                page.screenshot(path=str(shot), full_page=True, animations="disabled")
                shots.append(str(shot))
                details = page.evaluate("""() => ({
                    title: document.title,
                    h1: [...document.querySelectorAll('h1')].filter(e => e.getClientRects().length).map(e => e.innerText.trim()),
                    textLength: (document.querySelector('main') || document.body).innerText.trim().length,
                    scrollWidth: document.documentElement.scrollWidth,
                    brokenImages: [...document.images].filter(e => e.getClientRects().length && e.complete && !e.naturalWidth).map(e => e.src),
                    mainMedia: (() => { const root = document.querySelector('main') || document.body; return [...root.querySelectorAll('*')].filter(e => { if (!e.getClientRects().length) return false; const r = e.getBoundingClientRect(); return r.width >= 160 && r.height >= 120 && ((e.tagName === 'IMG' && e.naturalWidth) || getComputedStyle(e).backgroundImage.includes('url(')); }).length; })(),
                    nav: [...document.querySelectorAll('header nav a')].filter(e => e.getClientRects().length).map(e => ({text: e.innerText.trim(), href: e.pathname})),
                    placeholderText: /lorem ipsum|texte de remplissage|your text here|add your heading text here/i.test((document.querySelector('main') || document.body).innerText),
                    defaultFooter: /designed with wordpress|proudly powered by wordpress|propulsé par wordpress/i.test((document.querySelector('footer') || document.body).innerText)
                })""")
                details.update({"path": path, "width": width, "status": response.status if response else 0})
                pages.append(details)
                if details["status"] >= 400 or "Aperçu privé" in details["title"]:
                    issues.append(f"{path} ne s'affiche pas dans l'aperçu privé ({details['status']}).")
                if details["scrollWidth"] > width + 5:
                    issues.append(f"{path} déborde horizontalement à {width} px.")
                if details["brokenImages"]:
                    issues.append(f"{path} contient {len(details['brokenImages'])} image(s) cassée(s) à {width} px.")
                if details["placeholderText"]:
                    issues.append(f"{path} affiche encore du texte de remplissage.")
                if path == "/" and any(title.casefold() == "accueil" for title in details["h1"]):
                    issues.append("L'accueil affiche un titre de thème générique « Accueil ».")
                if path == "/" and not details["h1"]:
                    issues.append("L'accueil n'a aucun titre H1 visible.")
                if len(details["h1"]) > 1:
                    issues.append(f"{path} affiche plusieurs titres H1 visibles à {width} px.")
                if details["defaultFooter"]:
                    issues.append(f"{path} affiche encore la signature WordPress du thème.")
                if details["textLength"] < 80 and path not in system_paths:
                    issues.append(f"{path} est une page publiée presque vide.")
                if path == "/" and width == 1440:
                    if data["woocommerce"] and not details["mainMedia"]:
                        issues.append("L'accueil de la boutique ne présente aucun visuel de produit ou d'univers de marque.")
                    labels = [x["text"].casefold() for x in details["nav"] if x["text"]]
                    if len(data["pages"]) > 1 and not details["nav"]:
                        issues.append("Aucune navigation principale visible sur l'accueil.")
                    duplicates = sorted({label for label in labels if labels.count(label) > 1})
                    if duplicates:
                        issues.append("Le menu principal contient des entrées en double : " + ", ".join(duplicates) + ".")
                    if details["textLength"] < 300:
                        issues.append("L'accueil manque de contenu utile.")
        browser.close()
    report = {"issues": list(dict.fromkeys(issues)), "pages": pages, "screenshots": shots,
              "products": data["products"], "product_photos": data["product_photos"]}
    (SHOTS / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    try:
        print(json.dumps(review(), ensure_ascii=False))
    except Exception as error:
        print(json.dumps({"issues": ["Revue visuelle impossible : " + str(error)[:250]], "pages": [], "screenshots": []}, ensure_ascii=False))
        raise SystemExit(1)
