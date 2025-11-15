import os
from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from PIL import Image

# ---------- PATHS ----------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")

os.makedirs(INSTANCE_DIR, exist_ok=True)
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(INSTANCE_DIR, "canteen.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["SECRET_KEY"] = "secret123"

db = SQLAlchemy(app)

# ---------- MODELS ----------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True)
    password = db.Column(db.String(200))
    is_admin = db.Column(db.Boolean, default=False)

class MenuItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(400))
    price = db.Column(db.Integer, nullable=False)
    image = db.Column(db.String(200))


# ---------- IMAGE SAVE ----------
def save_image(file):
    if not file or file.filename == "":
        return None

    filename = secure_filename(file.filename)
    path = os.path.join(UPLOAD_FOLDER, filename)
    file.save(path)

    try:
        img = Image.open(path)
        if img.width > 800:
            h = int(img.height * 800 / img.width)
            img = img.resize((800, h))
            img.save(path)
    except:
        pass

    return filename


# ---------- PUBLIC ROUTES ----------
@app.route("/")
def index():
    items = MenuItem.query.order_by(MenuItem.id.desc()).all()
    return render_template("index.html", items=items)


@app.route("/item/<int:item_id>")
def item(item_id):
    item = MenuItem.query.get_or_404(item_id)
    return render_template("item.html", item=item)


@app.route("/add_to_cart", methods=["POST"])
def add_to_cart():
    item_id = request.form["item_id"]
    qty = int(request.form.get("qty", 1))

    cart = session.get("cart", {})
    cart[item_id] = cart.get(item_id, 0) + qty
    session["cart"] = cart

    flash("Added to cart", "success")
    return redirect(url_for("index"))


@app.route("/cart")
def cart():
    cart = session.get("cart", {})
    rows = []
    total = 0

    for item_id, qty in cart.items():
        item = MenuItem.query.get(int(item_id))
        if not item:
            continue
        subtotal = item.price * qty
        total += subtotal
        rows.append({"item": item, "qty": qty, "sub": subtotal})

    return render_template("cart.html", items=rows, total=total)


@app.route("/update_cart", methods=["POST"])
def update_cart():
    new_cart = {}
    for key, qty in request.form.items():
        if key.startswith("qty_") and int(qty) > 0:
            new_cart[key.split("_")[1]] = int(qty)

    session["cart"] = new_cart
    flash("Cart updated", "info")
    return redirect(url_for("cart"))


@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    if not session.get("cart"):
        flash("Cart is empty", "warning")
        return redirect(url_for("index"))

    if request.method == "POST":
        session["cart"] = {}
        flash("Order placed successfully!", "success")
        return redirect(url_for("index"))

    return render_template("checkout.html")


# ---------- ADMIN AUTH ----------
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        user = User.query.filter_by(username=username, password=password, is_admin=True).first()
        if user:
            session["admin"] = True
            return redirect(url_for("admin_dashboard"))
        flash("Invalid credentials", "danger")

    return render_template("login.html")


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin", None)
    flash("Logged out", "info")
    return redirect(url_for("index"))


def admin_required(fn):
    from functools import wraps
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper


# ---------- ADMIN PANEL ----------
@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    return render_template("admin/dashboard.html")


@app.route("/admin/items")
@admin_required
def admin_items():
    items = MenuItem.query.order_by(MenuItem.id.desc()).all()
    return render_template("admin/items.html", items=items)


@app.route("/admin/items/add", methods=["GET", "POST"])
@admin_required
def admin_add_item():
    if request.method == "POST":
        name = request.form["name"]
        desc = request.form.get("description")
        price = int(request.form["price"])
        file = request.files.get("image")
        filename = save_image(file)

        db.session.add(MenuItem(name=name, description=desc, price=price, image=filename))
        db.session.commit()

        flash("Item added", "success")
        return redirect(url_for("admin_items"))

    return render_template("admin/add_item.html")


@app.route("/admin/items/edit/<int:item_id>", methods=["GET", "POST"])
@admin_required
def admin_edit_item(item_id):
    item = MenuItem.query.get_or_404(item_id)

    if request.method == "POST":
        item.name = request.form["name"]
        item.description = request.form["description"]
        item.price = int(request.form["price"])

        file = request.files.get("image")
        if file and file.filename:
            item.image = save_image(file)

        db.session.commit()
        flash("Item updated", "info")
        return redirect(url_for("admin_items"))

    return render_template("admin/edit_item.html", item=item)


@app.route("/admin/items/delete/<int:item_id>")
@admin_required
def admin_delete_item(item_id):
    item = MenuItem.query.get_or_404(item_id)
    db.session.delete(item)
    db.session.commit()
    flash("Item deleted", "warning")
    return redirect(url_for("admin_items"))


# ---------- INITIAL DATA LOAD ----------
with app.app_context():
    db.create_all()

    # Create admin if missing
    if not User.query.filter_by(username="admin").first():
        db.session.add(User(username="admin", password="admin123", is_admin=True))
        db.session.commit()

    # Insert default dishes only on first run
    if MenuItem.query.count() == 0:
        default_items = [
            ("Veg Biryani", 120, "veg_biryani.jpg", "Delicious biryani cooked with vegetables"),
            ("Chicken Biryani", 150, "chicken_biryani.jpg", "Aromatic biryani with tender chicken"),
            ("Masala Dosa", 60, "masala_dosa.jpg", "Crispy dosa with chutney and sambar"),
            ("Idli Sambhar", 40, "idli_sambhar.jpg", "Soft idlis with traditional sambhar"),
            ("Veg Fried Rice", 90, "veg_fried_rice.jpg", "Chinese fried rice with vegetables"),
            ("Coffee", 20, "coffee.jpg", "Freshly brewed hot coffee"),
            ("Tea", 15, "tea.jpg", "Masala tea served hot"),
            ("Samosa", 10, "samosa.jpg", "Crispy potato-filled samosa"),
            ("Sandwich", 30, "sandwich.jpg", "Vegetable sandwich with sauces"),
        ]

        for name, price, img, desc in default_items:
            db.session.add(MenuItem(name=name, description=desc, price=price, image=img))
        db.session.commit()
        print("✔ Default dishes inserted")


# ---------- START SERVER ----------
if __name__ == "__main__":
    app.run(debug=True)
