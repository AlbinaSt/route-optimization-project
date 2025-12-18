
from flask import Flask, render_template, request, jsonify
import random
import math
import json
import uuid
from datetime import datetime
import boto3
from botocore.exceptions import ClientError

app = Flask(__name__)

# ---------------- Object Storage ----------------
S3_ENDPOINT = "https://storage.yandexcloud.net"
BUCKET_NAME = "route-optimization-results"
S3_FOLDER = "routes"

try:
    s3_client = boto3.client(
        's3',
        endpoint_url=S3_ENDPOINT,
        region_name='ru-central1'
    )
    s3_client.head_bucket(Bucket=BUCKET_NAME)
    STORAGE_ENABLED = True
except Exception:
    STORAGE_ENABLED = False


# ---------------- Utils ----------------
def haversine(p1, p2):
    R = 6371
    lat1, lon1 = p1
    lat2, lon2 = p2
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def route_length(route, points):
    dist = 0
    for i in range(len(route)):
        dist += haversine(points[route[i]], points[route[(i + 1) % len(route)]])
    return dist


def genetic_algorithm(points, generations, population_size=100, mutation_rate=0.02):
    n = len(points)
    population = [random.sample(range(n), n) for _ in range(population_size)]

    for _ in range(generations):
        population.sort(key=lambda r: route_length(r, points))
        next_gen = population[:10]

        while len(next_gen) < population_size:
            p1, p2 = random.sample(population[:50], 2)
            a, b = sorted(random.sample(range(n), 2))
            child = [-1]*n
            child[a:b] = p1[a:b]
            ptr = 0
            for x in p2:
                if x not in child:
                    while child[ptr] != -1:
                        ptr += 1
                    child[ptr] = x

            if random.random() < mutation_rate:
                i, j = random.sample(range(n), 2)
                child[i], child[j] = child[j], child[i]

            next_gen.append(child)

        population = next_gen

    best = min(population, key=lambda r: route_length(r, points))
    return best, route_length(best, points)


# ---------------- Routes ----------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/optimize", methods=["POST"])
def optimize():
    data = request.json
    n_points = int(data["points"])
    generations = int(data["generations"])

    # Random points inside Moscow bounding box
    points = [
        (
            random.uniform(55.55, 55.95),
            random.uniform(37.35, 37.85)
        )
        for _ in range(n_points)
    ]

    best_route, best_distance = genetic_algorithm(points, generations)

    result = {
        "id": str(uuid.uuid4()),
        "timestamp": datetime.utcnow().isoformat(),
        "points": points,
        "best_route": best_route,
        "distance_km": round(best_distance, 3),
        "generations": generations
    }

    if STORAGE_ENABLED:
        s3_client.put_object(
            Bucket=BUCKET_NAME,
            Key=f"{S3_FOLDER}/{result['id']}.json",
            Body=json.dumps(result, indent=2),
            ContentType="application/json"
        )

    return jsonify(result)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
