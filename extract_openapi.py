import json

from holiday_api.main import app


def generate_openapi():
    openapi_schema = app.openapi()

    with open("openapi.json", "w") as f:
        json.dump(openapi_schema, f, indent=2)
    print("Successfully generated openapi.json!")


if __name__ == "__main__":
    generate_openapi()
