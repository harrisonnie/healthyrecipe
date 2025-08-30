Healthy Meal - BRD v2 (MVP)

Run locally:
1) Create venv & activate
   py -3 -m venv .venv
   .venv\Scripts\activate

2) Install
   pip install -r requirements.txt

3) Start
   uvicorn main:app --reload
   Open http://127.0.0.1:8000

Features
- Input dish name -> healthified recipe
- Browse existing recipes (data/recipes.json)
- Target calories / carbs / fat
- Servings
- GI preference (low/medium/high)
- 3 alternative versions
- Cooking steps
- CSV export
- Developer API to add recipes:
  POST /api/recipes/add (form fields: name, ingredients_json, steps_json)
