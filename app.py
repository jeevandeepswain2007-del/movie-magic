import os
import uuid
from datetime import datetime, timezone
import boto3
from flask import Flask, jsonify, request

app = Flask(__name__)

REGION = os.getenv("AWS_DEFAULT_REGION", "ap-south-1")
SNS_TOPIC_ARN = os.getenv("SNS_TOPIC_ARN", "")

dynamodb = boto3.resource("dynamodb", region_name=REGION)
sns = boto3.client("sns", region_name=REGION)

users_table = dynamodb.Table("Users")
movies_table = dynamodb.Table("Movies")
bookings_table = dynamodb.Table("Bookings")


@app.get("/")
def home():
    return jsonify({"status": "Movie Magic API running"})


@app.post("/register")
def register():
    data = request.get_json(force=True)
    email = data["email"].strip().lower()
    users_table.put_item(
        Item={
            "email": email,
            "name": data.get("name", ""),
            "password": data["password"],  # Use hashing in production
        }
    )
    return jsonify({"message": "Registered", "email": email}), 201


@app.post("/login")
def login():
    data = request.get_json(force=True)
    email = data["email"].strip().lower()
    res = users_table.get_item(Key={"email": email})
    user = res.get("Item")
    if not user or user.get("password") != data.get("password"):
        return jsonify({"error": "Invalid credentials"}), 401
    return jsonify({"message": "Logged in", "email": email, "name": user.get("name", "")})


@app.post("/seed-movies")
def seed_movies():
    sample_movies = [
        {"movie_id": "m1", "title": "Interstellar", "genre": "Sci-Fi", "price": 250},
        {"movie_id": "m2", "title": "Inception", "genre": "Thriller", "price": 220},
        {"movie_id": "m3", "title": "Dune", "genre": "Sci-Fi", "price": 260},
    ]
    for m in sample_movies:
        movies_table.put_item(Item=m)
    return jsonify({"seeded": len(sample_movies)})


@app.get("/movies")
def search_movies():
    q = request.args.get("q", "").strip().lower()
    items = movies_table.scan().get("Items", [])
    if q:
        items = [
            m for m in items
            if q in m.get("title", "").lower() or q in m.get("genre", "").lower()
        ]
    return jsonify({"movies": items})


@app.post("/book")
def book_ticket():
    data = request.get_json(force=True)
    booking_id = str(uuid.uuid4())[:8]
    item = {
        "booking_id": booking_id,
        "email": data["email"].strip().lower(),
        "movie_id": data["movie_id"],
        "seats": data.get("seats", ["A1"]),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    bookings_table.put_item(Item=item)

    if SNS_TOPIC_ARN:
        sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Subject="Movie Magic Booking Confirmed",
            Message=f"Booking {booking_id} confirmed for {item['email']} - Movie {item['movie_id']} Seats: {', '.join(item['seats'])}",
        )
    return jsonify({"booking": item}), 201


@app.get("/history/<email>")
def history(email):
    email = email.strip().lower()
    items = bookings_table.scan().get("Items", [])
    user_bookings = [b for b in items if b.get("email") == email]
    return jsonify({"bookings": user_bookings})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
