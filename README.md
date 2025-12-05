# AWS IoT Edge Gateway Simulation

Welcome to the AWS IoT Edge Gateway Simulation project! 🚀

This project simulates an intelligent edge gateway that monitors sensor data (Temperature, Humidity, Power), executes local control logic, and syncs data to both a local InfluxDB and the AWS IoT Cloud. It also includes a Grafana dashboard for real-time visualization.

## 🌟 Features

- **Sensor Simulation**: Generates realistic data for Temperature, Humidity, and Power consumption.
- **Edge Logic**: Automatically controls a "Fan" and "Power Cut" switch based on configurable thresholds.
- **Local Data Storage**: Stores all telemetry data locally in an InfluxDB instance running in Docker.
- **Cloud Connectivity**:
  - Publishes telemetry to **AWS IoT Core** via MQTT.
  - Syncs data to **InfluxDB Cloud** for remote monitoring.
  - Handles network interruptions with a local queue and auto-backfill mechanism.
- **Visualization**: Pre-configured Grafana instance to visualize your edge data.
- **Device Shadow**: Supports AWS IoT Device Shadows for remote configuration of thresholds and operating modes.

## 🛠️ Prerequisites

Before you run this project, make sure you have the following installed:

- **Python 3.8+**
- **Docker & Docker Compose**
- **AWS Account** (with IoT Core set up)

## 🚀 Getting Started

### 1. Clone the Repository

```bash
git clone https://github.com/DawodRhman/IOT_Shadow_garfna.git
cd IOT_Shadow_garfna
```

### 2. Configure Environment Variables

Create a `.env` file in the root directory. You can use the example below as a template:

```ini
# AWS IoT Core Settings
AWS_IOT_ENDPOINT=your-endpoint.iot.region.amazonaws.com
AWS_IOT_PORT=8883
AWS_IOT_CLIENT_ID=my-edge-gateway

# Certificates (Place your certs in the 'certs' folder)
AWS_IOT_CA_PATH=certs/AmazonRootCA1.pem
AWS_IOT_CERT_PATH=certs/device-certificate.pem.crt
AWS_IOT_KEY_PATH=certs/private.pem.key

# InfluxDB Local Settings
INFLUX_LOCAL_URL=http://localhost:8086
INFLUX_LOCAL_TOKEN=local-edge-token
INFLUX_LOCAL_ORG=edge-org
INFLUX_LOCAL_BUCKET=edge-bucket

# InfluxDB Cloud Settings (Optional)
INFLUX_CLOUD_URL=https://us-east-1-1.aws.cloud2.influxdata.com
INFLUX_CLOUD_TOKEN=your-cloud-token
INFLUX_CLOUD_ORG=your-cloud-org
INFLUX_CLOUD_BUCKET=cloud-bucket
```

### 3. Setup Certificates

Place your AWS IoT certificates in the `certs/` directory:
- `AmazonRootCA1.pem`
- `device-certificate.pem.crt`
- `private.pem.key`

### 4. Start Local Services

Spin up the local InfluxDB and Grafana instances using Docker Compose:

```bash
docker-compose up -d
```

### 5. Install Python Dependencies

It's recommended to use a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 6. Run the Gateway

Start the main application:

```bash
python main.py
```

You should see logs indicating that the gateway is connected to MQTT, writing to local InfluxDB, and syncing to the cloud!

## 📊 Visualization

Access Grafana at `http://localhost:3000`.
- **Username**: `admin`
- **Password**: `admin` (or as configured in docker-compose)

## 🤝 Contributing

Feel free to open issues or submit pull requests if you have ideas for improvements!

## 📄 License

This project is open-source and available under the MIT License.
