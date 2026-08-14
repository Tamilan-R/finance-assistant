def categorize_transactions(transactions):
    rules = {
        "Food & Dining": [
            "food", "hotel", "bakery", "restaurant", "swiggy", "zomato",
            "dining", "canteen", "food court"
        ],
        "Transport": [
            "uber", "ola", "rapido", "travel", "travels", "bus", "train",
            "metro", "fuel", "petrol"
        ],
        "Shopping": [
            "amazon", "flipkart", "shopping", "mart", "store"
        ],
        "Groceries": [
            "grocery", "groceries", "supermarket", "reliance fresh"
        ],
        "Entertainment": [
            "movie", "cinema", "netflix", "spotify", "game"
        ],
        "Utilities & Bills": [
            "electricity", "water", "recharge", "jio", "airtel", "vi",
            "bsnl", "bill"
        ],
        "Health": [
            "medical", "hospital", "pharmacy", "medicals", "clinic"
        ],
        "Education": [
            "education", "school", "college", "university", "educational"
        ],
        "Income": [
            "salary", "income", "received from"
        ],
    }

    result = []

    for t in transactions:
        text = t["description"].lower()
        category = "Uncategorized"

        if t["type"] == "credit":
            category = "Income"
        else:
            for name, keywords in rules.items():
                if any(keyword in text for keyword in keywords):
                    category = name
                    break

        item = dict(t)
        item["category"] = category
        result.append(item)

    return result
