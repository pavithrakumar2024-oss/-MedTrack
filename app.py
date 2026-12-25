
from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
import os
import math
from datetime import date, timedelta

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "medtrack_secret_key")

DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "medtrack.db")

print("DATABASE LOCATION:", DATABASE)


# Database connection
def get_db_connection():
    conn = sqlite3.connect(DATABASE, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


# Create or update database table
def create_table():
    conn = get_db_connection()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS medicines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                batch_number TEXT,
                quantity INTEGER NOT NULL,
                price REAL NOT NULL,
                expiry_date TEXT
            )
        """)

        columns = [
            column["name"]
            for column in conn.execute(
                "PRAGMA table_info(medicines)"
            ).fetchall()
        ]

        # Add batch_number if missing
        if "batch_number" not in columns:
            conn.execute(
                "ALTER TABLE medicines ADD COLUMN batch_number TEXT"
            )

            # Copy old batch values if available
            if "batch" in columns:
                conn.execute("""
                    UPDATE medicines
                    SET batch_number = batch
                """)

        # Add expiry_date if missing
        if "expiry_date" not in columns:
            conn.execute(
                "ALTER TABLE medicines ADD COLUMN expiry_date TEXT"
            )

        conn.commit()

    finally:
        conn.close()


# Validate medicine details
def get_medicine_details():

    name = request.form.get("name", "").strip()
    batch_number = request.form.get("batch_number", "").strip()
    quantity_text = request.form.get("quantity", "").strip()
    price_text = request.form.get("price", "").strip()
    expiry = request.form.get("expiry_date", "").strip()

    if not name or not batch_number:
        raise ValueError("Medicine name and batch number are required.")

    try:
        quantity = int(quantity_text)
        price = float(price_text)
    except (ValueError, TypeError):
        raise ValueError("Enter valid quantity and price.")

    if quantity < 0 or price < 0 or not math.isfinite(price):
        raise ValueError("Quantity and price cannot be negative.")

    if expiry:
        try:
            date.fromisoformat(expiry)
        except ValueError:
            raise ValueError("Enter a valid expiry date.")

    return name, batch_number, quantity, price, expiry or None


# Home page
@app.route("/")
def index():
    return render_template("index.html")


# Dashboard
@app.route("/dashboard")
def dashboard():

    conn = get_db_connection()

    try:
        total = conn.execute(
            "SELECT COUNT(*) FROM medicines"
        ).fetchone()[0]

        quantity = conn.execute(
            "SELECT COALESCE(SUM(quantity), 0) FROM medicines"
        ).fetchone()[0]

        today = date.today()
        today_text = today.isoformat()
        next_month = (today + timedelta(days=30)).isoformat()

        expired = conn.execute(
            """
            SELECT COUNT(*) FROM medicines
            WHERE expiry_date < ?
            AND expiry_date IS NOT NULL
            AND expiry_date != ''
            """,
            (today_text,)
        ).fetchone()[0]

        expiring = conn.execute(
            """
            SELECT COUNT(*) FROM medicines
            WHERE expiry_date >= ?
            AND expiry_date <= ?
            """,
            (today_text, next_month)
        ).fetchone()[0]

        low_stock = conn.execute(
            "SELECT COUNT(*) FROM medicines WHERE quantity <= 10"
        ).fetchone()[0]

    finally:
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

    search = request.args.get("search", "").strip()

    conn = get_db_connection()

    try:
        records = conn.execute(
            """
            SELECT * FROM medicines
            WHERE name LIKE ? OR batch_number LIKE ?
            ORDER BY id DESC
            """,
            ('%' + search + '%', '%' + search + '%')
        ).fetchall()

    finally:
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

        try:
            name, batch_number, quantity, price, expiry = (
                get_medicine_details()
            )

            conn = get_db_connection()

            try:
                columns = [
                    column["name"]
                    for column in conn.execute(
                        "PRAGMA table_info(medicines)"
                    ).fetchall()
                ]
                
                insert_columns = [
                    "name",
                    "batch_number",
                    "quantity",
                    "price",
                    "expiry_date"
                ]
                values = [
                    name,
                    batch_number,
                    quantity,
                    price,
                    expiry or ""
                ]
                # Support old database batch column
                if "batch" in columns:
                    insert_columns.append("batch")
                    values.append(batch_number)
                # Support old database expiry column
                if "expiry" in columns:
                    insert_columns.append("expiry")
                    values.append(expiry or "")
                placeholders = ", ".join(["?"] * len(insert_columns))
                column_names = ", ".join(insert_columns)
                conn.execute(
                    f"""
                    INSERT INTO medicines ({column_names})
                    VALUES ({placeholders})
                    """,
                    values
                )

                conn.commit()

            finally:
                conn.close()

            flash("Medicine added successfully!")
            return redirect(url_for("medicines"))

        except ValueError as e:
            flash(str(e))
            return redirect(url_for("add_medicine"))

        except sqlite3.Error as e:
            print("DATABASE ERROR:", e)
            app.logger.exception("Error adding medicine")
            flash("Database error: " + str(e))
            return redirect(url_for("add_medicine"))

    return render_template("add_medicine.html")


# Edit medicine
@app.route("/edit/<int:id>", methods=["GET", "POST"])
def edit_medicine(id):

    conn = get_db_connection()

    try:
        medicine = conn.execute(
            "SELECT * FROM medicines WHERE id = ?",
            (id,)
        ).fetchone()

        if medicine is None:
            flash("Medicine not found.")
            return redirect(url_for("medicines"))

        if request.method == "POST":

            try:
                name, batch_number, quantity, price, expiry = (
                    get_medicine_details()
                )

                conn.execute(
                    """
                    UPDATE medicines SET
                    name = ?,
                    batch_number = ?,
                    quantity = ?,
                    price = ?,
                    expiry_date = ?
                    WHERE id = ?
                    """,
                    (name, batch_number, quantity, price, expiry, id)
                )

                conn.commit()

                flash("Medicine updated successfully!")
                return redirect(url_for("medicines"))

            except ValueError as e:
                flash(str(e))
                return redirect(url_for("edit_medicine", id=id))

            except sqlite3.Error:
                app.logger.exception("Error updating medicine")
                flash("Database error! Medicine could not be updated.")
                return redirect(url_for("edit_medicine", id=id))

        return render_template("edit.html", medicine=medicine)

    finally:
        conn.close()


# Delete medicine
@app.route("/delete/<int:id>", methods=["POST"])
def delete_medicine(id):

    conn = get_db_connection()

    try:
        cursor = conn.execute(
            "DELETE FROM medicines WHERE id = ?",
            (id,)
        )

        conn.commit()

        if cursor.rowcount > 0:
            flash("Medicine deleted successfully!")
        else:
            flash("Medicine not found.")

    except sqlite3.Error:
        app.logger.exception("Error deleting medicine")
        flash("Database error! Medicine could not be deleted.")

    finally:
        conn.close()

    return redirect(url_for("medicines"))


# Expiry alerts
@app.route("/expiry-alerts")
def expiry_alerts():

    today = date.today()
    today_text = today.isoformat()
    next_month = (today + timedelta(days=30)).isoformat()

    conn = get_db_connection()

    try:
        expired = conn.execute(
            """
            SELECT * FROM medicines
            WHERE expiry_date < ?
            AND expiry_date IS NOT NULL
            AND expiry_date != ''
            ORDER BY expiry_date
            """,
            (today_text,)
        ).fetchall()

        expiring = conn.execute(
            """
            SELECT * FROM medicines
            WHERE expiry_date >= ?
            AND expiry_date <= ?
            ORDER BY expiry_date
            """,
            (today_text, next_month)
        ).fetchall()

    finally:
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

    try:
        records = conn.execute(
            """
            SELECT * FROM medicines
            WHERE quantity <= 10
            ORDER BY quantity
            """
        ).fetchall()

    finally:
        conn.close()

    return render_template(
        "low_stock.html",
        medicines=records
    )


# Create database when application starts
create_table()


# Run Flask application
if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG") == "1"
    )
