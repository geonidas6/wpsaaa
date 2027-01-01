#!/usr/bin/env python3
"""Review a private tenant in one browser context so the preview cookie survives."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit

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
$photos=0;$sample=null;$physical=0;foreach($products as $id){if(has_post_thumbnail($id)){$photos++;}if(function_exists('wc_get_product')){$product=wc_get_product($id);if($product){if($product->needs_shipping()){$physical++;}if(!$sample&&$product->is_type('simple')&&$product->is_purchasable()&&$product->is_in_stock()){$sample=['id'=>$id,'name'=>$product->get_name()];}}}}
$gateways=[];if(function_exists('WC')&&WC()->payment_gateways()){foreach(WC()->payment_gateways()->payment_gateways() as $gateway){if($gateway->enabled==='yes'){$gateways[]=$gateway->id;}}}
$shipping=0;if(class_exists('WC_Shipping_Zones')){foreach(WC_Shipping_Zones::get_zones() as $zone){foreach($zone['shipping_methods'] as $method){if($method->enabled==='yes'){$shipping++;}}}$other=new WC_Shipping_Zone(0);foreach($other->get_shipping_methods() as $method){if($method->enabled==='yes'){$shipping++;}}}
echo wp_json_encode(['pages'=>$pages,'front'=>(int)get_option('page_on_front'),'shop'=>(int)get_option('woocommerce_shop_page_id'),'cart'=>(int)get_option('woocommerce_cart_page_id'),'checkout'=>(int)get_option('woocommerce_checkout_page_id'),'account'=>(int)get_option('woocommerce_myaccount_page_id'),'theme'=>get_option('template'),'woocommerce'=>class_exists('WooCommerce'),'products'=>count($products),'product_photos'=>$photos,'physical_products'=>$physical,'sample_product'=>$sample,'payment_gateways'=>$gateways,'shipping_methods'=>$shipping,'store_address'=>trim((string)get_option('woocommerce_store_address')),'terms_page'=>(int)get_option('woocommerce_terms_page_id'),'currency'=>get_option('woocommerce_currency')]);'''
    return json.loads(site_tool("wp", "eval", code))


def review() -> dict:
    data = inventory()
    ticket = site_tool("preview")
    origin = f"{urlsplit(ticket).scheme}://{urlsplit(ticket).netloc}"
    SHOTS.mkdir(parents=True, exist_ok=True)
    issues = []
    warnings = []
    if data["theme"] == "ipsum":
        issues.append("Le thème de démarrage Ipsum est encore actif et laisse une présentation WordPress générique.")
    if any(page["slug"] == "sample-page" for page in data["pages"]):
        issues.append("La page WordPress « Sample Page » est encore publiée.")
    if data["woocommerce"] and data["products"] and data["product_photos"] < data["products"]:
        issues.append(f"{data['products'] - data['product_photos']} produit(s) WooCommerce publié(s) n'ont aucune image principale.")
    paths = ["/"] + ["/" + page["slug"].strip("/") + "/" for page in data["pages"] if page["id"] != data["front"]]
    if len(paths) > 30:
        issues.append("Plus de 30 pages publiées : la revue visuelle doit couvrir aussi les pages restantes.")
    paths = list(dict.fromkeys(paths))[:30]
    system_paths = {"/" + page["slug"].strip("/") + "/" for page in data["pages"]
                    if page["id"] in {data["cart"], data["checkout"], data["account"]}}
    pages = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox", "--disable-dev-shm-usage"])
        context = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        page = context.new_page()
        browser_errors = []
        page.on("pageerror", lambda error: browser_errors.append((page.url, str(error)[:200])))
        first = page.goto(ticket, wait_until="domcontentloaded", timeout=30000)
        if not first or first.status >= 400 or "Aperçu privé" in page.title():
            browser.close()
            return {"issues": ["L'aperçu privé n'est pas accessible dans Chromium."], "pages": [], "screenshots": []}
        shots = []
        link_targets = set()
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
                    links: [...document.querySelectorAll('a[href]')].filter(e => e.getClientRects().length).map(e => e.href),
                    missingAlt: [...document.images].filter(e => e.getClientRects().length && !e.hasAttribute('alt')).length,
                    unnamedControls: [...document.querySelectorAll('a[href], button, input[type="submit"], input[type="button"]')].filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && !([e.getAttribute('aria-label'), e.getAttribute('title'), e.innerText, e.querySelector('img')?.getAttribute('alt'), e.querySelector('svg title')?.textContent].some(v => v && v.trim()))).length,
                    unlabeledFields: [...document.querySelectorAll('input:not([type="hidden"]):not([type="submit"]):not([type="button"]), select, textarea')].filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && !e.labels?.length && !e.getAttribute('aria-label') && !e.getAttribute('aria-labelledby')).length,
                    language: document.documentElement.lang,
                    navigationMs: Math.round(performance.getEntriesByType('navigation')[0]?.duration || 0),
                    loadedStyles: [...document.querySelectorAll('link[rel="stylesheet"]')].map(e => e.href),
                    loadedScripts: [...document.scripts].map(e => e.src).filter(Boolean),
                    lowContrast: (() => {
                      const channels = value => (value.match(/[\\d.]+/g) || []).map(Number);
                      const brightness = value => { const [r, g, b] = channels(value).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
                      const findings = [];
                      for (const element of document.querySelectorAll('h1,h2,h3,p,a,button')) {
                        if (!element.getClientRects().length || !element.innerText?.trim() || getComputedStyle(element).visibility === 'hidden') continue;
                        const style = getComputedStyle(element); let node = element; let background = 'rgb(255,255,255)'; let imageBackground = false;
                        while (node) { const current = getComputedStyle(node); if (current.backgroundImage !== 'none') { imageBackground = true; break; } const rgba = channels(current.backgroundColor); if (rgba.length >= 3 && (rgba.length < 4 || rgba[3] >= .95)) { background = current.backgroundColor; break; } node = node.parentElement; }
                        if (imageBackground) continue;
                        const first = brightness(style.color), second = brightness(background);
                        if (!Number.isFinite(first) || !Number.isFinite(second)) continue;
                        const ratio = (Math.max(first, second) + .05) / (Math.min(first, second) + .05);
                        const large = /^H[1-3]$/.test(element.tagName) || parseFloat(style.fontSize) >= 24;
                        if (ratio < (large ? 3 : 4.5)) findings.push({tag: element.tagName.toLowerCase(), text: element.innerText.trim().slice(0, 60), ratio: Math.round(ratio * 10) / 10});
                        if (findings.length >= 8) break;
                      }
                      return findings;
                    })(),
                    untranslatedCommerce: (() => { const text = (document.querySelector('main') || document.body).innerText; return ['Showing all', 'Default sorting', 'Read more', 'Home /'].filter(label => text.includes(label)); })(),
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
                if details["missingAlt"]:
                    issues.append(f"{path} contient {details['missingAlt']} image(s) sans attribut alt à {width} px.")
                if details["unnamedControls"]:
                    issues.append(f"{path} contient {details['unnamedControls']} lien(s) ou bouton(s) sans nom accessible à {width} px.")
                if details["unlabeledFields"]:
                    issues.append(f"{path} contient {details['unlabeledFields']} champ(s) sans libellé à {width} px.")
                if width == 1440 and details["lowContrast"]:
                    samples = "; ".join(f"{item['tag']} « {item['text']} » {item['ratio']}:1" for item in details["lowContrast"][:5])
                    issues.append(f"{path} contient du texte trop peu contrasté : {samples}.")
                if width == 1440 and details["language"].lower().startswith("fr") and details["untranslatedCommerce"]:
                    issues.append(f"{path} affiche des libellés de boutique encore en anglais : " + ", ".join(details["untranslatedCommerce"]) + ".")
                if details["language"].lower().startswith("fr") and any(
                    title.casefold() in {"my account", "checkout", "cart", "shop"} for title in details["h1"]
                ):
                    issues.append(f"{path} conserve un titre de page WooCommerce en anglais.")
                if not details["language"]:
                    issues.append(f"{path} ne déclare pas de langue HTML.")
                if details["navigationMs"] > 5000:
                    warnings.append(f"{path} a pris {details['navigationMs']} ms à charger à {width} px.")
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
                if width == 1440:
                    for target in details["links"]:
                        resolved = urljoin(origin + path, target)
                        parts = urlsplit(resolved)
                        if parts.netloc == urlsplit(origin).netloc and not parts.query and not parts.path.startswith(("/wp-admin", "/wp-login")):
                            link_targets.add(parts.path or "/")
        for path in sorted(link_targets - set(paths))[:30]:
            try:
                response = context.request.head(origin + path, timeout=10000, fail_on_status_code=False)
                if response.status in {405, 501}:
                    response = context.request.get(origin + path, timeout=10000, fail_on_status_code=False)
                if response.status >= 400:
                    issues.append(f"Le lien interne {path} répond HTTP {response.status}.")
            except Exception as error:
                warnings.append(f"Le lien interne {path} n'a pas pu être vérifié : {type(error).__name__}.")
        if browser_errors:
            issues.append(f"Le site déclenche {len(browser_errors)} erreur(s) JavaScript dans Chromium.")
        commerce_checks = {"cart": "not_tested", "payment_gateways": data["payment_gateways"], "currency": data["currency"],
                           "physical_products": data["physical_products"], "shipping_methods": data["shipping_methods"],
                           "store_address_present": bool(data["store_address"]), "terms_page_present": bool(data["terms_page"])}
        if data["woocommerce"] and data["sample_product"] and data["cart"]:
            cart_page = next((item for item in data["pages"] if item["id"] == data["cart"]), None)
            if cart_page:
                try:
                    page.set_viewport_size({"width": 1440, "height": 900})
                    page.goto(origin + "/?add-to-cart=" + str(data["sample_product"]["id"]), wait_until="domcontentloaded", timeout=30000)
                    page.goto(origin + "/" + cart_page["slug"].strip("/") + "/", wait_until="domcontentloaded", timeout=30000)
                    # Cart blocks fetch their contents from the Store API after DOMContentLoaded.
                    # Match a real cart row, not a product suggestion in the empty-cart view.
                    cart_product = page.locator(
                        ".wc-block-cart-items .wc-block-components-product-name, "
                        ".woocommerce-cart-form .cart_item .product-name"
                    ).filter(has_text=data["sample_product"]["name"]).first
                    cart_product.wait_for(state="visible", timeout=15000)
                    commerce_checks["cart"] = "passed"
                    cart_shot = SHOTS / "cart-filled-1440.png"
                    page.screenshot(path=str(cart_shot), full_page=True, animations="disabled")
                    shots.append(str(cart_shot))
                except Exception:
                    commerce_checks["cart"] = "failed"
                if commerce_checks["cart"] == "failed":
                    issues.append("Le parcours Ajouter au panier → Panier WooCommerce ne fonctionne pas avec le produit de recette.")
        if data["woocommerce"] and not data["payment_gateways"]:
            warnings.append("Aucun mode de paiement WooCommerce n'est activé ; la vente n'est pas opérationnelle.")
        if data["woocommerce"] and data["physical_products"] and not data["shipping_methods"]:
            warnings.append("Aucune méthode de livraison WooCommerce n'est active pour les produits physiques.")
        if data["woocommerce"] and data["products"] and not data["physical_products"]:
            warnings.append("Tous les produits WooCommerce sont virtuels ; vérifier si des articles physiques doivent être livrés.")
        if data["woocommerce"] and data["products"] and not data["store_address"]:
            warnings.append("L'adresse de la boutique WooCommerce n'est pas renseignée.")
        if data["woocommerce"] and data["products"] and not data["terms_page"]:
            warnings.append("Les conditions de vente WooCommerce ne sont pas reliées à une page réelle.")
        browser.close()
    report = {"issues": list(dict.fromkeys(issues)), "pages": pages, "screenshots": shots,
              "warnings": list(dict.fromkeys(warnings)), "browser_errors": browser_errors[:10],
              "commerce_checks": commerce_checks, "products": data["products"], "product_photos": data["product_photos"]}
    (SHOTS / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    try:
        print(json.dumps(review(), ensure_ascii=False))
    except Exception as error:
        print(json.dumps({"issues": ["Revue visuelle impossible : " + str(error)[:250]], "pages": [], "screenshots": []}, ensure_ascii=False))
        raise SystemExit(1)
