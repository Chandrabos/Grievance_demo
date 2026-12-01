
import pandas as pd

from database import get_connection

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import KMeans
from sklearn.tree import DecisionTreeClassifier


def get_complaints():

    conn = get_connection()

    df = pd.read_sql_query(
        "SELECT * FROM complaints",
        conn
    )

    conn.close()

    return df


# 1. RECURRING PATTERN DETECTION

def recurring_patterns():

    df = get_complaints()

    if len(df) < 2:
        return {
            "message": "At least 2 complaints required."
        }

    df["combined"] = (
        df["problem"].fillna("") + " " +
        df["department"].fillna("") + " " +
        df["district"].fillna("")
    )

    vectorizer = TfidfVectorizer(
        stop_words="english",
        max_features=3000,
        ngram_range=(1, 2)
    )

    X = vectorizer.fit_transform(df["combined"])

    n_clusters = min(5, len(df))

    model = KMeans(
        n_clusters=n_clusters,
        random_state=42,
        n_init=10
    )

    df["cluster"] = model.fit_predict(X)

    results = []

    for cluster_id, group in df.groupby("cluster"):

        if len(group) < 2:
            continue

        results.append({
            "cluster": int(cluster_id),
            "complaint_count": len(group),
            "state": group["state"].mode()[0],
            "district": group["district"].mode()[0],
            "department": group["department"].mode()[0],
            "examples": group["problem"].head(5).tolist()
        })

    return {
        "total_complaints": len(df),
        "recurring_groups": results,
        "message": "Pattern analysis completed."
    }


# 2. ROOT CAUSE ANALYSIS

def root_cause_analysis():

    df = get_complaints()

    if len(df) < 10:
        return {
            "message": "At least 10 complaints required."
        }

    if df["status"].nunique() < 2:
        return {
            "message": "Both Pending and Solved records are required."
        }

    df["problem_length"] = df["problem"].str.len()

    df["department_code"] = pd.factorize(
        df["department"]
    )[0]

    df["district_code"] = pd.factorize(
        df["district"]
    )[0]

    X = df[[
        "problem_length",
        "department_code",
        "district_code"
    ]]

    y = df["status"].map({
        "Pending": 0,
        "Solved": 1
    })

    model = DecisionTreeClassifier(
        max_depth=4,
        random_state=42
    )

    model.fit(X, y)

    importance = dict(zip(
        X.columns,
        model.feature_importances_.round(3).tolist()
    ))

    groups = []

    for (district, department), group in df.groupby(
        ["district", "department"]
    ):

        groups.append({
            "district": district,
            "department": department,
            "total": len(group),
            "pending": int(
                (group["status"] == "Pending").sum()
            ),
            "solved": int(
                (group["status"] == "Solved").sum()
            )
        })

    groups.sort(
        key=lambda x: x["pending"],
        reverse=True
    )

    return {
        "message": "Decision Tree analysis completed.",
        "feature_importance": importance,
        "department_analysis": groups,
        "interpretation": (
            "This identifies patterns associated with complaint "
            "resolution status. It does not prove the physical "
            "or administrative root cause."
        )
    }


# 3. REPEAT COMPLAINT PREVENTION

def prevention_analysis():

    df = get_complaints()

    if df.empty:
        return {
            "message": "No complaints available."
        }

    results = []

    for (state, district, department), group in df.groupby(
        ["state", "district", "department"]
    ):

        total = len(group)

        pending = int(
            (group["status"] == "Pending").sum()
        )

        solved = int(
            (group["status"] == "Solved").sum()
        )

        risk_score = min(
            100,
            int((total * 10) + (pending * 5))
        )

        if total >= 5:
            alert = "HIGH RECURRING ACTIVITY"

        elif total >= 3:
            alert = "MEDIUM RECURRING ACTIVITY"

        else:
            alert = "LOW ACTIVITY"

        recommendations = []

        if total >= 3:
            recommendations.append(
                "Inspect the affected service area."
            )

        if pending >= 3:
            recommendations.append(
                "Review pending complaints and assign resources."
            )

        if solved >= 2:
            recommendations.append(
                "Verify whether previous solutions have prevented recurrence."
            )

        if not recommendations:
            recommendations.append(
                "Continue monitoring this area."
            )

        results.append({
            "state": state,
            "district": district,
            "department": department,
            "total": total,
            "pending": pending,
            "solved": solved,
            "risk_score": risk_score,
            "alert": alert,
            "recommendations": recommendations
        })

    results.sort(
        key=lambda x: x["risk_score"],
        reverse=True
    )

    return {
        "message": "Prevention analysis completed.",
        "results": results
    }
