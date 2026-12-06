
import requests

DAILYMED_BASE_URL = "https://dailymed.nlm.nih.gov/dailymed/services/v2"


def search_dailymed(drug_name: str):
    url = f"{DAILYMED_BASE_URL}/spls.json"

    params = {
        "drug_name": drug_name,
        "pagesize": 10,
        "page": 1
    }

    try:
        response = requests.get(
            url,
            params=params,
            timeout=15
        )

        response.raise_for_status()
        return response.json()

    except requests.RequestException as error:
        print("DailyMed API request failed:", type(error).__name__)
        return None

import xml.etree.ElementTree as ET


def get_dailymed_label(setid: str):

    url = (
        f"https://dailymed.nlm.nih.gov/"
        f"dailymed/services/v2/spls/{setid}.xml"
    )

    try:
        response = requests.get(url, timeout=20)
        response.raise_for_status()

        root = ET.fromstring(response.content)

        sections = []

        for section in root.findall(".//{*}section"):

            title_element = section.find("./{*}title")
            text_element = section.find("./{*}text")

            if title_element is None:
                continue

            title = " ".join(title_element.itertext()).strip()

            content = ""

            if text_element is not None:
                content = " ".join(
                    text_element.itertext()
                ).strip()

            sections.append({
                "title": title,
                "content": content
            })

        return {
            "setid": setid,
            "total_sections": len(sections),
            "sections": sections
        }

    except (requests.RequestException, ET.ParseError) as error:

        print("DailyMed XML extraction failed:", error)
        return None

def extract_medicine_data(setid: str):
    """
    Extract structured medicine information from DailyMed SPL XML.
    Does not insert anything into PostgreSQL.
    """

    url = (
        f"https://dailymed.nlm.nih.gov/"
        f"dailymed/services/v2/spls/{setid}.xml"
    )

    try:
        response = requests.get(url, timeout=20)
        response.raise_for_status()

        root = ET.fromstring(response.content)

        # Handle XML namespaces
        def local_name(tag):
            return tag.split("}")[-1]

        def get_text(element):
            if element is None:
                return None

            value = "".join(element.itertext()).strip()
            return value if value else None

        def find_first_text(parent, tag_name):
            for element in parent.iter():
                if local_name(element.tag) == tag_name:
                    value = get_text(element)
                    if value:
                        return value
            return None

        # Extract brand name and dosage form
        brand_name = None
        dosage_form = None

        for element in root.iter():
            if local_name(element.tag) == "manufacturedProduct":

                direct_name = None
                direct_form = None

                for child in element:
                    if local_name(child.tag) == "name":
                        direct_name = get_text(child)

                    elif local_name(child.tag) == "formCode":
                        direct_form = child.attrib.get("displayName")

                if direct_name:
                    brand_name = direct_name
                    dosage_form = direct_form
                    break

        # Extract generic name
        generic_name = None

        for element in root.iter():
            if local_name(element.tag) == "genericMedicine":
                generic_name = find_first_text(element, "name")
                if generic_name:
                    break

        # Extract active ingredients and strengths
        ingredients = []

        for element in root.iter():
            if local_name(element.tag) != "ingredient":
                continue

            if element.attrib.get("classCode") != "ACTIB":
                continue

            ingredient_name = find_first_text(
                element, "ingredientSubstance"
            )

            if not ingredient_name:
                continue

            # Get actual ingredient substance name
            substance = next(
                (
                    child for child in element.iter()
                    if local_name(child.tag) == "ingredientSubstance"
                ),
                None
            )

            ingredient_name = (
                find_first_text(substance, "name")
                if substance is not None else None
            )

            quantity = next(
                (
                    child for child in element.iter()
                    if local_name(child.tag) == "quantity"
                ),
                None
            )

            strength = None

            if quantity is not None:
                numerator = next(
                    (
                        child for child in quantity.iter()
                        if local_name(child.tag) == "numerator"
                    ),
                    None
                )

                if numerator is not None:
                    value = numerator.attrib.get("value")
                    unit = numerator.attrib.get("unit")

                    if value and unit:
                        strength = f"{value} {unit}"

            if ingredient_name:
                item = ingredient_name

                if strength:
                    item = f"{item} {strength}"

                if item not in ingredients:
                    ingredients.append(item)

        # Extract manufacturer
        manufacturer = None

        for element in root.iter():
            if local_name(element.tag) == "representedOrganization":
                manufacturer = find_first_text(element, "name")
                if manufacturer:
                    break

        # Extract NDC using the NDC code system
        product_ndc = None

        for element in root.iter():
            if (
                local_name(element.tag) == "code"
                and element.attrib.get("codeSystem")
                == "2.16.840.1.113883.6.69"
            ):
                product_ndc = element.attrib.get("code")
                if product_ndc:
                    break

        # Extract route if available
        route = None

        for element in root.iter():
            if local_name(element.tag) == "routeCode":
                route = element.attrib.get("displayName")

                if not route:
                    route = get_text(element)

                if route:
                    break

        # Get complete label sections using existing function
        label_data = get_dailymed_label(setid)

        label_text = None

        if label_data:
            label_text = "\n\n".join(
                f"{section['title']}\n{section['content']}"
                for section in label_data.get("sections", [])
            )

        return {
            "source": "DailyMed",
            "external_id": setid,
            "brand_name": brand_name,
            "generic_name": generic_name,
            "active_ingredients": (
                ", ".join(ingredients) if ingredients else None
            ),
            "dosage_form": dosage_form,
            "route": route,
            "manufacturer": manufacturer,
            "product_ndc": product_ndc,
            "label_text": label_text
        }

    except (requests.RequestException, ET.ParseError) as error:
        print("Medicine extraction failed:", error)
        return None
    