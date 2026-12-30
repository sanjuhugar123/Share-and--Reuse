# Share & Reuse 🌿

> **Intelligent Surplus Food & Reusable/Recycled Clothes Redistribution Platform**  
> *5th Semester Computer Science / Engineering Academic Project*  
> Location Focus: Bagalkote & Surroundings, Karnataka

---

## 📌 Project Overview
**Share & Reuse** is a full-stack web platform bridging individuals, banquet halls, restaurants, and colleges having surplus food and reusable/damaged textiles with verified charitable organizations (NGOs, orphanages, old-age homes, food redistribution networks) and industrial textile upcycling/recycling centers.

Unlike ordinary donation portals, this system features **intelligent location-based matching** using the **Haversine great-circle distance algorithm** combined with an **Urgent Food Shelf-Life Alert System** and **Dual-Stream Textile Segregation (Wearable vs. Industrial Recycling)**.

---

## 🌟 Key Innovations & Technical Highlights

1. **Urgent Food Matching Algorithm**:
   - Collects food preparation time, pickup deadline, storage conditions (*hot, ambient, refrigerated, frozen*), and allergen notes.
   - Automatically computes shelf-life remaining: if $\le 4\text{ hours}$, triggers urgent dispatch alerts to nearby food redistribution networks and orphanages.
2. **Dual-Stream Clothing Routing**:
   - **Reusable Condition**: Routed to NGOs, orphanages, and old age homes for direct beneficiary wear.
   - **Damaged / Fabric Scrap**: Automatically routed to Textile Recyclers & Upcyclers to divert scrap from municipal landfills.
3. **Location-Based Proximity Engine**:
   - Uses the **Haversine formula** to calculate true distance in kilometers between donor and verified recipients.
   - Visualizes live interactive maps with Leaflet & OpenStreetMap.
4. **Secure OTP Handover**:
   - Generates a 4-digit PIN for the donor. The organization volunteer enters this PIN at the time of physical handover to confirm receipt.
5. **Impact Analytics & Appreciation Certificates**:
   - Real-time Chart.js visualizations for admin oversight.
   - Printable Certificate of Social Impact for donors upon completion.

---

## 👥 User Roles

| Role | Features |
| :--- | :--- |
| **Donor** | Post surplus food or reusable/damaged clothing, track pickups, and view handover PINs |
| **Organization** | Accept donations, manage pickups, and confirm handovers |
| **Admin** | Verify organizations, manage users, and view impact statistics |

The login page does not provide demo credentials. Admin access is provisioned for one
configured account using private `ADMIN_EMAIL` and `ADMIN_PASSWORD` settings. Set both
in the deployment environment or the local `.env` file before starting the app. Use a
unique password of at least 12 characters; the app rejects unconfigured admin accounts.

---

## 🛠️ Technology Stack

- **Backend**: Python 3.13, Flask 3.1, Flask-SQLAlchemy, Werkzeug
- **Database**: SQLite by default or PostgreSQL through `DATABASE_URL`
- **Frontend**: HTML5, CSS3, JavaScript (ES6+), Bootstrap 5.3, Bootstrap Icons
- **Mapping & Geolocation**: Leaflet.js, OpenStreetMap
- **Data Analytics**: Chart.js

---

## 🚀 Quick Start Guide

### 1. Activate Environment & Install Dependencies
Open PowerShell inside the project directory:
```powershell
# Navigate to project folder
cd "C:\Users\SANJU\OneDrive\Desktop\Mini project"

# Activate virtual environment
.\venv\Scripts\Activate.ps1

# Install requirements (already installed in venv)
pip install -r requirements.txt
```

### 2. Run Database Seeding (Pre-loaded with Bagalkote Data)
```powershell
python seed_data.py
```

### 3. Run the Flask Web Application
```powershell
python app.py
```
Open your web browser and visit:  
👉 **`http://localhost:5000`**

### Email OTP Setup for Registration
For local development, the app reads `DATABASE_URL` from the root `.env` file when run with `python app.py`. Put your Neon connection string there to store users in Neon:

```dotenv
DATABASE_URL=postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require
```

Registration and password reset codes use SMTP, separate from Neon. For local development, add your provider settings to the root `.env` file:

```dotenv
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=yourgmail@gmail.com
SMTP_PASSWORD=your-google-app-password
SMTP_FROM=yourgmail@gmail.com
SMTP_USE_TLS=true
```

Replace these example values with credentials from your SMTP provider. For Gmail, use a Google App Password, not your normal account password. The `.env` file is ignored by Git; keep credentials private. Restart `python app.py` after saving the file. The code expires after 10 minutes; resending is limited to once per minute.

For a hosted deployment, add the same `SMTP_*` values as environment variables in the hosting provider's project settings and redeploy. The local `.env` file is not uploaded with the app, so SMTP settings from it are not available on the hosted server. If delivery still fails, check the server logs for `Password reset code delivery failed` to see the SMTP provider's rejection reason.

### 4. Run Automated Test Suite
```powershell
python test_app.py
```

---

## Database Configuration

The app uses the local SQLite database by default. To use PostgreSQL, set `DATABASE_URL` in the root `.env` file or in the hosting provider's environment settings, then restart or redeploy the app. MySQL is not supported by the current runtime configuration.

---

## 📂 Project Directory Structure

```
share_and_reuse/
├── app.py                   # Main Flask application & route controllers
├── config.py                # Database configuration (SQLite / PostgreSQL)
├── models.py                # Database models (User, Org, Donation, Food, Clothes, etc.)
├── matching.py              # Haversine distance & Urgent-food recommendation engine
├── seed_data.py             # Realistic test data seeder (Bagalkote hotels, NGOs, recyclers)
├── test_app.py              # Automated test suite
├── requirements.txt         # Python package dependencies
├── README.md                # Documentation & quick start guide
├── database/
│   ├── schema.sql           # Pure MySQL 8.0 DDL schema script
│   └── seed_data.sql        # MySQL sample insert queries
├── static/
│   ├── css/style.css        # Custom styles, badges, animations, print rules
│   ├── js/main.js           # Expiry countdown timers, form toggles, location helpers
│   └── uploads/             # User-uploaded donation photos
└── templates/
    ├── base.html            # Responsive layout with role-based navigation & footer
    ├── index.html           # Landing page with impact counters & live listings
    ├── login.html           # Login screen
    ├── register.html        # Registration screen for Donors & Organizations
    ├── donor_dashboard.html # Donor dashboard with stats & active listings
    ├── create_donation.html # Donation form with dynamic food/clothes fields & map pin
    ├── nearby_orgs.html     # Proximity map & ranked nearby matching organizations
    ├── donation_detail.html # Item details, live status tracker & OTP display
    ├── org_dashboard.html   # Organization dashboard with urgent food banner & filters
    ├── accepted_pickups.html# Dispatch management & OTP handover verification
    ├── donation_history.html# Complete history & impact records
    ├── certificate.html     # Printable certificate of appreciation
    ├── admin_dashboard.html # Admin analytics, Chart.js graphs & verification queue
    └── report_issue.html    # Complaint & feedback submission form
```
