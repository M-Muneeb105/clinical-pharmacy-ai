
import requests

OPENFDA_BASE_URL = "https://api.fda.gov/drug/label.json"


def search_openfda(drug_name: str):
    """
    Search medicine labels from the openFDA API.
    """

    if not drug_name or not drug_name.strip():
        print("FAILED: Medicine name is empty.")
        return None

    params = {
        "search": f'openfda.generic_name:"{drug_name.strip()}"',
        "limit": 5
    }

    try:
        response = requests.get(
            OPENFDA_BASE_URL,
            params=params,
            timeout=20
        )

        response.raise_for_status()

        return response.json()

    except requests.RequestException as error:
        print("openFDA API request failed:", type(error).__name__)
        return None


def extract_openfda_medicine(drug_name: str):
    """
    Extract useful medicine information from openFDA.
    """

    data = search_openfda(drug_name)

    if not data or not data.get("results"):
        print("FAILED: No medicine data found.")
        return None

    medicine = data["results"][0]
    info = medicine.get("openfda", {})

    def first_value(field):
        values = info.get(field, [])
        return values[0] if values else None

    return {
        "source": "openFDA",
        "external_id": medicine.get("id"),
        "brand_name": first_value("brand_name"),
        "generic_name": first_value("generic_name"),
        "active_ingredients": medicine.get("active_ingredient", [None])[0],
        "dosage_form": first_value("dosage_form"),
        "route": first_value("route"),
        "manufacturer": first_value("manufacturer_name"),
        "product_ndc": first_value("product_ndc"),
        "label_text": "\n\n".join(
            str(value)
            for field in [
                "indications_and_usage",
                "dosage_and_administration",
                "warnings",
                "contraindications",
                "adverse_reactions",
                "drug_interactions"
            ]
            for value in medicine.get(field, [])
        )
    }
