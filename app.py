
from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
from datetime import date, timedelta

app = Flask(__name__)
app.secret_key = "medtrack_secret_key"

DATABASE = "medtrack.db"
import os
print("DATABASE LOCATION:", os.path.abspath(DATABASE))

# Database connection
def get_db_connection():
    conn = sqlite3.connect(DATABASE, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn

# Create database table
def create_table():
    conn = get_db_connection()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS medicines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            batch_number TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            price REAL NOT NULL,
            expiry_date TEXT
        )
    """)

    # Check whether expiry_date column exists
    columns = conn.execute(
        "PRAGMA table_info(medicines)"
    ).fetchall()

    column_names = [column["name"] for column in columns]

    # Add missing batch_number column
    if "batch_number" not in column_names:
        conn.execute(
            "ALTER TABLE medicines ADD COLUMN batch_number TEXT"
        )

        if "batch" in column_names:
            conn.execute(
                "UPDATE medicines SET batch_number = batch"
            )

    # Add missing expiry_date column
    if "expiry_date" not in column_names:
        conn.execute(
            "ALTER TABLE medicines ADD COLUMN expiry_date TEXT"
        )

    conn.commit()
    conn.close()


# Home page
@app.route("/")
def index():
    return render_template("index.html")


# Dashboard
@app.route("/dashboard")
def dashboard():

    conn = get_db_connection()

    total = conn.execute(
        "SELECT COUNT(*) FROM medicines"
    ).fetchone()[0]

    quantity = conn.execute(
        "SELECT COALESCE(SUM(quantity), 0) FROM medicines"
    ).fetchone()[0]

    today = date.today().isoformat()
    next_month = (date.today() + timedelta(days=30)).isoformat()

    expired = conn.execute(
        "SELECT COUNT(*) FROM medicines WHERE expiry_date < ?",
        (today,)
    ).fetchone()[0]

    expiring = conn.execute(
        """SELECT COUNT(*) FROM medicines
        WHERE expiry_date >= ? AND expiry_date <= ?""",
        (today, next_month)
    ).fetchone()[0]

    low_stock = conn.execute(
        "SELECT COUNT(*) FROM medicines WHERE quantity <= 10"
    ).fetchone()[0]

    conn.close()

    return render_template(
        "dashboard.html",
        total=total,
        quantity=quantity,
        expired=expired,
        expiring=expiring,
        low_stock=low_stock
    )


# Display all medicines
@app.route("/medicines")
def medicines():

    search = request.args.get("search", "")

    conn = get_db_connection()

    records = conn.execute(
        """SELECT * FROM medicines
        WHERE name LIKE ? OR batch_number LIKE ?
        ORDER BY id DESC""",
        ('%' + search + '%', '%' + search + '%')
    ).fetchall()

    conn.close()

    return render_template(
        "medicines.html",
        medicines=records,
        search=search
    )


# Add medicine
@app.route("/add", methods=["GET", "POST"])
def add_medicine():

    if request.method == "POST":

        name = request.form["name"].strip()
        batch_number = request.form["batch_number"].strip()
        quantity = int(request.form["quantity"])
        price = float(request.form["price"])
        expiry = request.form["expiry_date"]

        if not name or not batch_number or quantity < 0 or price < 0:
            flash("Please enter valid medicine details.")
            return redirect(url_for("add_medicine"))

        conn = get_db_connection()
        columns = [
            column["name"]
            for column in conn.execute(
                 "PRAGMA table_info(medicines)"
            ).fetchall()
        ]
        if "batch" in columns:
            conn.execute(
                """INSERT INTO medicines
                (name, batch, batch_number, quantity, price, expiry_date)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (name, batch_number, batch_number, quantity, price, expiry)
            )
        else:
            conn.execute(
                """INSERT INTO medicines
                (name, batch_number, quantity, price, expiry_date)
                VALUES (?, ?, ?, ?, ?)""",
                (name, batch_number, quantity, price, expiry)
            )


        

        conn.commit()
        conn.close()

        flash("Medicine added successfully!")

        return redirect(url_for("medicines"))

    return render_template("add_medicine.html")


# Edit medicine
@app.route("/edit/<int:id>", methods=["GET", "POST"])
def edit_medicine(id):

    conn = get_db_connection()

    medicine = conn.execute(
        "SELECT * FROM medicines WHERE id = ?",
        (id,)
    ).fetchone()

    if medicine is None:
        conn.close()
        flash("Medicine not found.")
        return redirect(url_for("medicines"))

    if request.method == "POST":

        name = request.form["name"].strip()
        batch = request.form["batch_number"].strip()
        quantity = int(request.form["quantity"])
        price = float(request.form["price"])
        expiry = request.form["expiry_date"]

        if not name or not batch or quantity < 0 or price < 0:
            flash("Please enter valid details.")
            conn.close()
            return redirect(url_for("edit_medicine", id=id))

        conn.execute(
            """UPDATE medicines SET
            name=?, batch_number=?, quantity=?,
            price=?, expiry_date=?
            WHERE id=?""",
            (name, batch, quantity, price, expiry, id)
        )

        conn.commit()
        conn.close()

        flash("Medicine updated successfully!")

        return redirect(url_for("medicines"))

    conn.close()

    return render_template("edit.html", medicine=medicine)


# Delete medicine
@app.route("/delete/<int:id>", methods=["POST"])
def delete_medicine(id):

    conn = get_db_connection()

    conn.execute(
        "DELETE FROM medicines WHERE id=?",
        (id,)
    )

    conn.commit()
    conn.close()

    flash("Medicine deleted successfully!")

    return redirect(url_for("medicines"))


# Expiry alerts
@app.route("/expiry-alerts")
def expiry_alerts():

    today = date.today().isoformat()
    next_month = (date.today() + timedelta(days=30)).isoformat()

    conn = get_db_connection()

    expired = conn.execute(
        "SELECT * FROM medicines WHERE expiry_date < ?",
        (today,)
    ).fetchall()

    expiring = conn.execute(
        """SELECT * FROM medicines
        WHERE expiry_date >= ? AND expiry_date <= ?
        ORDER BY expiry_date""",
        (today, next_month)
    ).fetchall()

    conn.close()

    return render_template(
        "expiry_alerts.html",
        expired=expired,
        expiring=expiring
    )


# Low stock alerts
@app.route("/low-stock")
def low_stock():

    conn = get_db_connection()

    records = conn.execute(
        """SELECT * FROM medicines
        WHERE quantity <= 10
        ORDER BY quantity"""
    ).fetchall()

    conn.close()

    return render_template(
        "low_stock.html",
        medicines=records
    )

# Create or update database when application starts
create_table()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)

