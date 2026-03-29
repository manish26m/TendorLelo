# TendorLelo Elite — Deployment Guide 🚀

The TendorLelo platform consists of heavy event-driven architecture (Kafka, Neo4j, MongoDB, Elasticsearch) plus Python crawler microservices and a Next.js frontend. 

It **cannot** be deployed to standard serverless platforms (like Heroku or Vercel) in its entirety. You need a **Cloud Virtual Machine (VPS)** for the backend, and **Vercel** for the frontend.

---

## 🏗️ 1. Backend Infrastructure (AWS EC2, DigitalOcean, or Hetzner)

The backend needs at least **8GB RAM / 4 vCPUs** (16GB recommended) due to Kafka, Elasticsearch, and Neo4j.

### Step-by-Step Server Setup:
1. **Spin up an Ubuntu 22.04 / 24.04 Server**
   - *Cheap option:* Hetzner Cloud (CPX31: 4 cores, 8GB RAM for ~$10/mo)
   - *AWS option:* t3.xlarge instance

2. **SSH into the server and install Docker:**
   ```bash
   curl -fsSL https://get.docker.com -o get-docker.sh
   sudo sh get-docker.sh
   sudo usermod -aG docker $USER
   ```

3. **Clone your repository securely:**
   ```bash
   git clone <your-github-repo-url>
   cd tendorlelo
   ```

4. **Set up Production Credentials:**
   Copy `.env.example` to `.env` and configure real passwords:
   ```bash
   cp .env.example .env
   nano .env
   # -> Fill in GEMINI_API_KEY, NEO4J_PASSWORD, MONGO_INITDB_ROOT_PASSWORD, etc.
   ```

5. **Spin up Core Databases (Kafka, MongoDB, Elastic, Neo4j):**
   ```bash
   docker compose up -d
   ```

6. **Initialize Kafka Topics:**
   ```bash
   bash infra/kafka/init_topics.sh
   ```

### Running the Python Microservices in Production
Instead of running them manually, we should build Dockerfiles for the microservices.
For MVP, run them using PM2 (a process manager) directly on the VM:

```bash
sudo apt install python3-pip python3-venv npm -y
sudo npm install -g pm2

# Setup Virtual Environment
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install
playwright install-deps

# Start services daemonized
cd services/api && pm2 start "uvicorn main:app --host 0.0.0.0 --port 8000" --name "fastapi"
cd ../crawler && pm2 start "scrapy crawl gem" --name "scraper-gem"
cd ../ocr_service && pm2 start "python ocr_engine.py" --name "ocr-worker"
cd ../ai_extractor && pm2 start "python tender_extractor.py" --name "ai-extractor"
cd ../scoring && pm2 start "python opportunity_scorer.py" --name "scorer"
cd ../vendor_intelligence && pm2 start "python graph_writer.py" --name "graph-writer"

pm2 save
pm2 startup
```

---

## 🌐 2. Frontend Deployment (Vercel)

The Next.js dashboard is entirely static/server-rendered and works perfectly on Vercel (Free Tier).

1. Push your entire `tendorlelo` codebase to a **private GitHub repository**.
2. Go to **vercel.com** → Add New Project.
3. Import your GitHub repository.
4. **Important Configuration in Vercel:**
   - **Root Directory:** Edit this and set it to `frontend` (since Next.js is not in the root folder).
   - **Environment Variables:** Add your backend's public IP Address: `NEXT_PUBLIC_API_URL=http://<YOUR_EC2_IP>:8000`
5. Click **Deploy**. Vercel will give you a live HTTPS URL (e.g., `https://tendorlelo-elite.vercel.app`).

---

## 🔒 3. Securing the Production API
Currently, `uvicorn` runs on `http://0.0.0.0:8000`. To properly secure this:
1. Buy a domain (e.g., `api.tendorlelo.in`).
2. Point its A-record to your Cloud VM IP.
3. Install **Nginx** and **Certbot** on your VM to put a free SSL certificate in front of FastAPI.
   ```bash
   sudo apt install nginx certbot python3-certbot-nginx -y
   # Configure Nginx reverse proxy to point to localhost:8000
   sudo certbot --nginx -d api.tendorlelo.in
   ```
4. Update your Vercel `NEXT_PUBLIC_API_URL` to the secure `https://api.tendorlelo.in` URL.
