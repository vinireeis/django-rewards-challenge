#!/bin/bash
# Quick start script for the Car Rental API

echo "Car Rental API - Setup Script"
echo "=============================="
echo ""

# Detect if ensurepip is available; if not, bootstrap pip manually
ensurepip_ok() {
    python3 -m ensurepip --version &>/dev/null
}

setup_venv() {
    echo "Creating virtual environment..."
    if ensurepip_ok; then
        python3 -m venv venv
    else
        echo "ensurepip not available -- bootstrapping pip manually..."
        python3 -m venv --without-pip venv
        VENV_PYTHON="venv/bin/python3"
        if [ ! -f "$VENV_PYTHON" ]; then
            VENV_PYTHON="venv/bin/python"
        fi
        "$VENV_PYTHON" -c "
import urllib.request, sys
url = 'https://bootstrap.pypa.io/get-pip.py'
urllib.request.urlretrieve(url, '/tmp/get-pip.py')
" && "$VENV_PYTHON" /tmp/get-pip.py
    fi
}

if [ ! -d "venv" ]; then
    setup_venv
fi

echo "Activating virtual environment..."
source venv/bin/activate

echo "Installing dependencies..."
pip install -r requirements.txt

echo "Running migrations..."
python3 manage.py migrate

echo "Loading sample data..."
python3 manage.py shell < init_data.py

echo "Verifying setup with tests..."
venv/bin/python manage.py test --verbosity=0 2>/dev/null && echo "All tests passing!" || echo "Warning: some tests failed. Run 'python manage.py test' for details."

echo ""
echo "Setup complete!"
echo ""
echo "To start the server:"
echo "  python manage.py runserver"
echo ""
echo "To run tests:"
echo "  python manage.py test rentals"
echo "  # or"
echo "  pytest"
echo ""
echo "API available at: http://localhost:8000/api/"
echo "Admin panel at: http://localhost:8000/admin/"
echo ""

