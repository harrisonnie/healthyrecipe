from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from typing import Dict, Tuple, List, Optional
import io, csv, json, math, os

app = FastAPI(title="Healthy Meal (BRD v2)")
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

DATA_PATH = os.path.join("data", "recipes.json")

NUTRITION_DB: Dict[str, Tuple[float, float, float, float]] = {
    "chicken breast": (165, 31, 0, 3.6),
    "extra-lean ground beef": (170, 26, 0, 7),
    "firm tofu": (76, 8, 1.9, 4.8),
    "egg": (155, 13, 1.1, 11),
    "salmon": (208, 20, 0, 13),
    "white rice (cooked)": (130, 2.4, 28.7, 0.3),
    "brown rice (cooked)": (123, 2.7, 25.6, 1.0),
    "whole-wheat spaghetti (cooked)": (124, 5.3, 26, 0.9),
    "rice noodles (cooked)": (108, 0.9, 25, 0.2),
    "quinoa (cooked)": (120, 4.4, 21.3, 1.9),
    "oats (cooked)": (71, 2.5, 12, 1.5),
    "broccoli": (55, 3.7, 11.1, 0.6),
    "bell pepper": (31, 1, 7, 0.3),
    "carrot": (41, 0.9, 9.6, 0.2),
    "spinach": (23, 2.9, 3.6, 0.4),
    "onion": (40, 1.1, 9.3, 0.1),
    "tomato": (18, 0.9, 3.9, 0.2),
    "olive oil": (884, 0, 0, 100),
    "canola oil": (884, 0, 0, 100),
    "soy sauce (low-sodium)": (53, 8, 4.9, 0.6),
    "sugar": (387, 0, 100, 0),
    "erythritol (sweetener)": (0, 0, 0, 0),
    "peanuts": (567, 25.8, 16.1, 49.2),
    "cashews": (553, 18.2, 30.2, 43.8),
    "garlic": (149, 6.4, 33.1, 0.5),
    "tomato sauce": (29, 1.4, 6, 0.2),
    "parmesan": (431, 38, 4.1, 29),
    "greek yogurt (low-fat)": (63, 5.5, 3.6, 2.3),
    "cottage cheese (low-fat)": (81, 11.1, 3.4, 2.3),
    "protein powder (whey)": (400, 80, 10, 7),
}

GI_MAP: Dict[str, str] = {
    "white rice (cooked)": "high",
    "brown rice (cooked)": "medium",
    "quinoa (cooked)": "low",
    "whole-wheat spaghetti (cooked)": "medium",
    "rice noodles (cooked)": "high",
    "oats (cooked)": "low",
    "sugar": "high",
    "erythritol (sweetener)": "low",
}

def load_recipes() -> Dict[str, Dict]:
    if not os.path.exists(DATA_PATH): return {}
    with open(DATA_PATH, "r", encoding="utf-8") as f: return json.load(f)

def save_recipes(db: Dict[str, Dict]):
    with open(DATA_PATH, "w", encoding="utf-8") as f: json.dump(db, f, indent=2)

def to_nutrition(ingr: str, grams: float):
    kcal100, p100, c100, f100 = NUTRITION_DB[ingr]; factor = grams / 100.0
    return {"kcal": kcal100 * factor, "protein": p100 * factor, "carbs": c100 * factor, "fat": f100 * factor}

def sum_nutrition(ingredients: Dict[str, float]):
    total = {"kcal":0.0,"protein":0.0,"carbs":0.0,"fat":0.0}; per_item = {}
    for k,g in ingredients.items():
        if k not in NUTRITION_DB: continue
        n = to_nutrition(k,g); per_item[k]=n
        for key in total: total[key]+=n[key]
    return per_item,total

def clone(d): return {k: float(v) for k,v in d.items()}

def replace_if_exists(d, old, new, ratio=1.0):
    if old in d:
        grams = d.pop(old)
        d[new] = d.get(new, 0.0) + grams*ratio

def limit_oil(d, max_grams=12.0):
    for oil in ("olive oil","canola oil"):
        if oil in d: d[oil] = min(d[oil], max_grams)

def add_default_veg(d, min_total=150.0):
    veg_candidates=[("broccoli",120),("bell pepper",80),("spinach",80),("carrot",80)]
    veg_total=sum(d.get(v,0.0) for v,_ in veg_candidates)
    if veg_total<min_total:
        v,g=veg_candidates[0]; d[v]=d.get(v,0.0)+g

def gi_ok(ingredient, gi_pref):
    if not gi_pref: return True
    gi = GI_MAP.get(ingredient)
    if not gi: return True
    order={"low":0,"medium":1,"high":2}
    return order[gi] <= order[gi_pref]

def filter_by_gi(d, gi_pref):
    if not gi_pref: return d
    filtered={}
    for k,g in d.items():
        if gi_ok(k, gi_pref):
            filtered[k]=g
        else:
            if k=="white rice (cooked)": filtered["brown rice (cooked)"]=filtered.get("brown rice (cooked)",0.0)+g
            elif k=="rice noodles (cooked)": filtered["oats (cooked)"]=filtered.get("oats (cooked)",0.0)+g
            elif k=="sugar": filtered["erythritol (sweetener)"]=filtered.get("erythritol (sweetener)",0.0)+g
            else: filtered[k]=g
    return filtered

def healthify(base, gi_pref=None):
    healthy=clone(base)
    replace_if_exists(healthy,"white rice (cooked)","brown rice (cooked)",1.0)
    if "extra-lean ground beef" in healthy:
        add_tofu = healthy["extra-lean ground beef"]*0.25
        healthy["extra-lean ground beef"]*=0.85
        healthy["firm tofu"]=healthy.get("firm tofu",0.0)+add_tofu
    if "sugar" in healthy:
        healthy["erythritol (sweetener)"]=healthy.get("erythritol (sweetener)",0.0)+healthy["sugar"]
        healthy.pop("sugar")
    limit_oil(healthy,12.0); add_default_veg(healthy,150.0)
    healthy=filter_by_gi(healthy, gi_pref)
    return healthy

def scale_all(ingredients, factor): return {k:max(0.0,v*factor) for k,v in ingredients.items()}

def adjust_macros(ingredients, target_kcal=None, target_carbs=None, target_fat=None):
    per_item,total = sum_nutrition(ingredients)
    current=ingredients
    if target_kcal and total["kcal"]>0:
        current=scale_all(current, target_kcal/total["kcal"]); limit_oil(current,15.0)
        per_item,total = sum_nutrition(current)
    if target_carbs is not None:
        carb_order=["brown rice (cooked)","whole-wheat spaghetti (cooked)","quinoa (cooked)","oats (cooked)","rice noodles (cooked)"]
        chosen=None
        for c in carb_order:
            if c in current: chosen=c; break
        if chosen is None: chosen="brown rice (cooked)"; current[chosen]=0.0
        carbs100 = NUTRITION_DB[chosen][2]
        per_item,total = sum_nutrition(current)
        diff_c = target_carbs - total["carbs"]
        grams_change = diff_c / (carbs100/100.0) if carbs100>0 else 0
        current[chosen]=max(0.0, current.get(chosen,0.0)+grams_change)
        per_item,total = sum_nutrition(current)
    if target_fat is not None:
        oil = "olive oil" if "olive oil" in current else ("canola oil" if "canola oil" in current else "olive oil")
        if oil not in current: current[oil]=0.0
        fat100 = NUTRITION_DB[oil][3]
        per_item,total = sum_nutrition(current)
        diff_f = target_fat - total["fat"]
        grams_change = diff_f / (fat100/100.0) if fat100>0 else 0
        current[oil]=max(0.0, current.get(oil,0.0)+grams_change); limit_oil(current,20.0)
        per_item,total = sum_nutrition(current)
    return current

def rule_generate_from_name(name: str):
    base={"chicken breast":160,"brown rice (cooked)":180,"broccoli":200,"olive oil":10}
    lname=name.lower()
    if "beef" in lname:
        base["extra-lean ground beef"]=base.pop("chicken breast"); base["firm tofu"]=40
    if "tofu" in lname:
        base["firm tofu"]=220; base["chicken breast"]=0
    if "salmon" in lname:
        base["salmon"]=170; base["chicken breast"]=0
    if "spaghetti" in lname or "pasta" in lname:
        base["whole-wheat spaghetti (cooked)"]=base.pop("brown rice (cooked)"); base["tomato sauce"]=160
    return base

def alternatives(healthy):
    alt=[]
    a1=clone(healthy); limit_oil(a1,8.0)
    if "peanuts" in a1:
        grams=a1.pop("peanuts"); a1["cashews"]=a1.get("cashews",0.0)+grams*0.7
    add_default_veg(a1,220.0); alt.append(a1)

    a2=clone(healthy)
    for c in ["brown rice (cooked)","whole-wheat spaghetti (cooked)","quinoa (cooked)","oats (cooked)"]:
        if c in a2: a2[c]*=0.7; break
    if "firm tofu" in a2: a2["firm tofu"]*=1.25
    else: a2["firm tofu"]=80.0
    alt.append(a2)

    a3=clone(healthy); a3["greek yogurt (low-fat)"]=a3.get("greek yogurt (low-fat)",0.0)+120
    a3["protein powder (whey)"]=a3.get("protein powder (whey)",0.0)+25; alt.append(a3)
    return alt

def recipe_to_csv_bytes(ingredients, per_item, total, filename="recipe.csv"):
    import io, csv
    output=io.StringIO(); w=csv.writer(output)
    w.writerow(["Ingredient","Weight (g)","Kcal","Protein (g)","Carbs (g)","Fat (g)"])
    for name,grams in ingredients.items():
        n=per_item.get(name,{"kcal":0,"protein":0,"carbs":0,"fat":0})
        w.writerow([name,f"{grams:.0f}",f"{n['kcal']:.0f}",f"{n['protein']:.1f}",f"{n['carbs']:.1f}",f"{n['fat']:.1f}"])
    w.writerow([]); w.writerow(["Total","-",f"{total['kcal']:.0f}",f"{total['protein']:.1f}",f"{total['carbs']:.1f}",f"{total['fat']:.1f}"])
    data=output.getvalue().encode("utf-8"); output.close(); return data

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    db=load_recipes(); names=sorted(db.keys())
    return templates.TemplateResponse("index.html", {"request": request, "names": names})

@app.post("/generate", response_class=HTMLResponse)
async def generate(request: Request,
                   old_menu_name: str = Form(...),
                   target_kcal: float | None = Form(None),
                   target_carbs: float | None = Form(None),
                   target_fat: float | None = Form(None),
                   servings: int | None = Form(None),
                   gi_preference: str | None = Form(None)):
    name=(old_menu_name or "").strip().lower(); db=load_recipes()

    if name in db:
        base=db[name]["ingredients"]; steps=db[name].get("steps", []); base_source="database"
    else:
        base=rule_generate_from_name(name)
        steps=["Prep ingredients (dice proteins and vegetables).","Cook protein until done; set aside if needed.",
               "Sauté vegetables and aromatics.","Combine with protein, season to taste, and serve."]
        base_source="rule-generated"

    if servings and servings>1: base=scale_all(base, float(servings))

    healthy=healthify(base, gi_preference)
    if target_kcal or target_carbs or target_fat:
        healthy=adjust_macros(healthy, target_kcal, target_carbs, target_fat)
    per_item,total = sum_nutrition(healthy)

    alts=alternatives(healthy); alt_infos=[]
    for i,a in enumerate(alts, start=1):
        pi,tt = sum_nutrition(a); alt_infos.append({"idx":i,"ingredients":a,"per_item":pi,"total":tt})

    return templates.TemplateResponse("result.html", {
        "request": request, "old_menu_name": old_menu_name, "base_used": base_source,
        "healthy": healthy, "per_item": per_item, "total": total,
        "target_kcal": target_kcal, "target_carbs": target_carbs, "target_fat": target_fat,
        "gi_preference": gi_preference, "alternatives": alt_infos, "steps": steps
    })

@app.post("/export_csv")
async def export_csv(request: Request, ingredients: str = Form(...), totals: str = Form(...), filename: str = Form("recipe.csv")):
    ing=json.loads(ingredients); tot=json.loads(totals)
    per_item,_ = sum_nutrition(ing); csv_bytes=recipe_to_csv_bytes(ing, per_item, tot, filename)
    return StreamingResponse(io.BytesIO(csv_bytes), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename={filename}"})

@app.get("/api/recipes", response_class=JSONResponse)
async def api_recipes(): return load_recipes()

@app.post("/api/recipes/add")
async def api_add_recipe(name: str = Form(...), ingredients_json: str = Form(...), steps_json: str = Form("[]")):
    try:
        ingredients=json.loads(ingredients_json); steps=json.loads(steps_json)
        db=load_recipes(); db[name.lower()]={"ingredients":ingredients,"steps":steps}; save_recipes(db)
        return {"ok": True}
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
