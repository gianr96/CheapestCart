# CheapestCart

CheapestCart is a smart shopping assistant that helps users compare product prices across multiple supermarkets and discover the best deal in seconds.

![Python](https://img.shields.io/badge/Python-3.11%2B-blue) ![React Native](https://img.shields.io/badge/React%20Native-Expo-8A2BE2) ![TypeScript](https://img.shields.io/badge/TypeScript-5.x-blue)

## Why CheapestCart

Grocery shopping can be time-consuming and expensive. CheapestCart brings together price intelligence and a simple mobile experience so users can quickly compare products and make smarter choices.

## Key Features

- scrape and collect product data from supermarket sources;
- normalize and match similar products intelligently;
- compare prices and highlight the best option;
- explore results through a mobile-friendly interface;
- keep track of search history and related statistics.

## Project Structure

- backend/: API, scrapers, comparison engine, and business logic;
- frontend/: Expo mobile app with screens for search, history, and statistics;
- shared assets and UI components.

## Tech Stack

### Backend
- Python
- FastAPI
- Playwright
- TheFuzz / Levenshtein
- Pydantic

### Frontend
- React Native
- Expo
- Expo Router
- TypeScript

## Quick Start

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
# On Windows:
# .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

### Frontend

```bash
cd frontend
npm install
npm start
```

## How It Works

1. The backend gathers product information from supermarket sources.
2. Product names are normalized and matched using fuzzy comparison.
3. The app presents the results and highlights the most convenient option.

## Screenshots

You can add screenshots of the app here to showcase the interface and user flow.

![Home screen](images/home.png)

![Comparison results](images/results.png)

![History or statistics](images/history.png)

## Notes

The backend includes an example simulation in main.py to test the comparison engine without launching the full app.

## Contributing

Contributions are welcome. If you would like to improve the project, feel free to open an issue or submit a pull request.

## License

This project is still under development and can be adapted to your specific use case.
