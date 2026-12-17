import json
from holiday_api.main import app

def generate_openapi():
    # Force FastAPI to generate the OpenAPI schema dictionary
    openapi_schema = app.openapi()

    # Dump the schema to a local file
    with open("openapi.json", "w") as f:
        json.dump(openapi_schema, f, indent=2)
    print("Successfully generated openapi.json!")

if __name__ == "__main__":
    generate_openapi()
