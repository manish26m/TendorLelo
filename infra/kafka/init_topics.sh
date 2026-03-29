#!/bin/bash
# Initialize Kafka topics for TendorLelo Elite

echo "Waiting for Kafka to be ready..."
sleep 15

KAFKA_BROKER="localhost:9092"

topics=(
    "raw.tenders.scraped"
    "raw.vendors.scraped"
    "raw.pdfs.downloaded"
    "processed.tenders"
    "processed.vendors"
    "alerts.new_tender"
    "alerts.vendor_match"
)

for topic in "${topics[@]}"; do
    echo "Creating topic: $topic"
    docker exec tendor_kafka kafka-topics \
        --create \
        --if-not-exists \
        --bootstrap-server $KAFKA_BROKER \
        --partitions 3 \
        --replication-factor 1 \
        --topic $topic
done

echo "Topic creation complete."
docker exec tendor_kafka kafka-topics --list --bootstrap-server $KAFKA_BROKER
