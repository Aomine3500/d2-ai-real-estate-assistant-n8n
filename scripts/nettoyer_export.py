"""Nettoie les exports JSON des workflows n8n de D2 avant publication sur GitHub.

Usage :  python scripts/nettoyer_export.py "<dossier des exports>" workflows

Lit chaque fichier .json du dossier d'entrée (jamais modifié), remplace les
identifiants personnels par des valeurs d'exemple, enregistre une copie propre
dans le dossier de sortie, puis vérifie qu'il ne reste rien de sensible.
"""
import json
import re
import sys
from pathlib import Path

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ID_GOOGLE = re.compile(r"/d/[A-Za-z0-9_-]{20,}")
EMAILS_OK = ("example.com", "exemple.com")

# Nom de fichier propre selon le nom du workflow
NOMS = {
    "Agent": "D2_agent_orange_grove.json",
    "Alert": "D2_alert_manager.json",
    "Telegram": "D2_channel_telegram.json",
    "Web chat": "D2_channel_web_chat.json",
    "Book viewing": "D2_tool_book_viewing.json",
    "Free slots": "D2_tool_free_slots.json",
}
# Noms génériques pour les identifiants (le nom d'origine peut contenir un compte)
CREDS = {
    "googleSheetsOAuth2Api": "Google Sheets account",
    "googleCalendarOAuth2Api": "Google Calendar account",
    "gmailOAuth2": "Gmail account",
    "telegramApi": "Telegram bot",
    "openRouterApi": "OpenRouter account",
    "groqApi": "Groq account",
}
# Ce qui ne doit plus apparaître après nettoyage
INTERDITS = [
    (re.compile(r"[A-Za-z0-9_-]{30,}@group\.calendar\.google\.com"), "ID d'agenda Google"),
    (re.compile(r"/d/(?!YOUR_)[A-Za-z0-9_-]{20,}"), "ID de document Google"),
    (re.compile(r"ahmadznouda|ahmed\.znouda|znouda@", re.I), "adresse personnelle"),
    (re.compile(r'"(webhookId|instanceId)"'), "webhookId / instanceId"),
    (re.compile(r'"id"\s*:\s*"[A-Za-z0-9]{10,}"\s*,\s*"name"\s*:\s*"(Google|Gmail|Telegram|OpenRouter|Groq)'), "ID d'identifiant n8n"),
]


def email_exemple(m):
    adresse = m.group(0)
    if adresse.endswith(EMAILS_OK):
        return adresse
    if adresse.endswith("@group.calendar.google.com"):
        return "YOUR_CALENDAR_ID@group.calendar.google.com"
    return "manager@example.com"


def nettoyer_texte(s):
    s = EMAIL.sub(email_exemple, s)
    return ID_GOOGLE.sub("/d/YOUR_GOOGLE_SHEET_ID", s)


def nettoyer(obj, cle=None):
    if isinstance(obj, dict):
        if obj.get("__rl"):  # sélecteur de document, feuille, agenda ou sous-workflow
            obj = dict(obj)
            valeur = str(obj.get("value", ""))
            if obj.get("mode") in ("list", "id", "url") and not valeur.startswith("="):
                obj["value"] = f"YOUR_{(cle or 'ID').upper()}"
            obj.pop("cachedResultUrl", None)
            if "cachedResultName" in obj:
                obj["cachedResultName"] = nettoyer_texte(str(obj["cachedResultName"]))
            return obj
        out = {}
        for k, v in obj.items():
            if k in ("webhookId", "instanceId"):
                continue
            if k == "credentials":  # garde le type, retire l'ID et le nom du compte
                out[k] = {t: {"id": "", "name": CREDS.get(t, t)} for t in v}
            elif k == "chatId" and not str(v).startswith("="):
                out[k] = "YOUR_TELEGRAM_CHAT_ID"  # une expression ({{ ... }}) est gardée
            else:
                out[k] = nettoyer(v, k)
        return out
    if isinstance(obj, list):
        return [nettoyer(v, cle) for v in obj]
    if isinstance(obj, str):
        return nettoyer_texte(obj)
    return obj


def nom_sortie(nom_workflow):
    for mot, fichier in NOMS.items():
        if mot.lower() in nom_workflow.lower():
            return fichier
    return re.sub(r"[^A-Za-z0-9]+", "_", nom_workflow).strip("_") + ".json"


def main(entree, sortie):
    entree, sortie = Path(entree), Path(sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    fichiers = sorted(entree.glob("*.json"))
    if not fichiers:
        sys.exit(f"Aucun fichier .json dans {entree}")
    problemes = 0
    for f in fichiers:
        wf = json.loads(f.read_text(encoding="utf-8"))
        wf = nettoyer(wf)
        for k in ("id", "versionId", "pinData", "shared", "triggerCount"):
            wf.pop(k, None)
        wf["active"] = False
        wf.get("settings", {}).pop("errorWorkflow", None)
        texte = json.dumps(wf, ensure_ascii=False, indent=2)
        cible = sortie / nom_sortie(wf.get("name", f.stem))
        cible.write_text(texte + "\n", encoding="utf-8")
        restes = [libelle for motif, libelle in INTERDITS if motif.search(texte)]
        problemes += len(restes)
        etat = "OK" if not restes else "A VERIFIER : " + ", ".join(restes)
        print(f"{etat:<12} {f.name}  ->  {cible}")
    print("\nNettoyage terminé." if not problemes else f"\n{problemes} point(s) à vérifier avant le commit.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit('Usage : python scripts/nettoyer_export.py "<dossier des exports>" workflows')
    main(sys.argv[1], sys.argv[2])
