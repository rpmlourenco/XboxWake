"""Visual smoke test against the explicit localhost preview only; never production."""
import argparse
import json
from pathlib import Path
import time
from urllib.request import Request,urlopen
from playwright.sync_api import sync_playwright,expect

parser=argparse.ArgumentParser()
parser.add_argument("--browser",default=None,help="Optional installed Chrome executable")
args=parser.parse_args()
root=Path(__file__).resolve().parents[1]
shots=root/"docs/ui";shots.mkdir(exist_ok=True)
base="http://127.0.0.1:8765/"
for attempt in range(30):
    try:
        with urlopen(base+"api/state",timeout=1) as response:initial=json.load(response)
        break
    except OSError:
        if attempt==29:raise
        time.sleep(.2)
assert initial.get("preview") is True,"Refuse to mutate a production UI"
# Make local preview tests repeatable without touching Supervisor or disk options.
for controller in initial["options"]["controllers"]:
    if controller["mac"]=="7e:ed:8a:a3:12:04":
        request=Request(base+"api/controllers/delete",data=json.dumps({"address":controller["mac"]}).encode(),
                        headers={"Content-Type":"application/json","X-XboxWake-CSRF":initial["csrf"]})
        with urlopen(request,timeout=2):pass
with sync_playwright() as p:
    context=p.chromium.launch_persistent_context(str(root/".preview-browser"),executable_path=args.browser,
        headless=True,viewport={"width":1240,"height":940},
        args=["--disable-background-networking","--disable-component-update","--disable-sync","--no-first-run"])
    context.route("**/*",lambda route:route.continue_())  # Disable cached development assets.
    page=context.pages[0];errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    page.goto(base,wait_until="networkidle")
    expect(page.get_by_text("Comando Xbox",exact=True)).to_be_visible()
    page.screenshot(path=str(shots/"dashboard-desktop.png"),full_page=True)
    page.get_by_role("button",name="Adicionar comando",exact=True).click()
    dialog=page.get_by_role("dialog")
    expect(dialog.get_by_text("Vamos encontrar o teu comando.",exact=True)).to_be_visible()
    page.screenshot(path=str(shots/"discovery-start.png"))
    dialog.get_by_role("button",name="Iniciar descoberta").click()
    dialog.get_by_role("button",name="Confirmar",exact=True).wait_for(timeout=15000)
    page.screenshot(path=str(shots/"discovery-found.png"))
    dialog.get_by_role("button",name="Confirmar",exact=True).click()
    dialog.get_by_role("button",name="Já desliguei o comando").click()
    dialog.get_by_label("Nome do comando",exact=True).wait_for(timeout=15000)
    dialog.get_by_label("Nome do comando",exact=True).fill("Comando da sala")
    page.wait_for_timeout(2500)
    expect(dialog.get_by_label("Nome do comando",exact=True)).to_have_value("Comando da sala")
    page.screenshot(path=str(shots/"discovery-confirmed.png"))
    dialog.get_by_role("button",name="Adicionar comando",exact=True).click()
    expect(dialog).not_to_be_visible()
    expect(page.get_by_text("Comando da sala",exact=True)).to_be_visible()
    page.get_by_role("switch",name="Ativar Comando da sala").click()
    expect(page.get_by_role("switch",name="Ativar Comando da sala")).to_have_attribute("aria-checked","false")
    page.get_by_role("button",name="Editar Comando da sala").click()
    dialog.get_by_label("Nome",exact=True).fill("Comando <Sala>")
    dialog.get_by_role("button",name="Guardar alterações").click()
    expect(page.get_by_text("Comando <Sala>",exact=True)).to_be_visible()
    page.get_by_role("button",name="Editar Comando <Sala>").click()
    dialog.get_by_label("Nome",exact=True).fill("Comando da sala")
    dialog.get_by_role("button",name="Guardar alterações").click()
    page.wait_for_timeout(4200)
    page.set_viewport_size({"width":390,"height":844});page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),"Mobile horizontal overflow"
    page.screenshot(path=str(shots/"dashboard-mobile.png"),full_page=True)
    page.get_by_role("button",name="Definições",exact=True).click()
    expect(dialog.get_by_text("Ao teu ritmo.",exact=True)).to_be_visible()
    page.screenshot(path=str(shots/"settings-mobile.png"))
    dialog.get_by_role("button",name="Fechar",exact=True).click()
    assert not errors,errors
    print("UI PASS: discovery, confirmation, save, stable form input, edit/toggle, escaped names, mobile, settings; no JS errors")
    context.close()
