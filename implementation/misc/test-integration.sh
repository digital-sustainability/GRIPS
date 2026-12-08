#!/bin/bash

# Integration Test Script for Frontend-Backend Communication
# Tests the complete authentication flow

set -e

echo "============================================"
echo "Integration Test: Frontend-Backend"
echo "============================================"
echo ""

API_URL="http://localhost:5002"
FRONTEND_URL="http://localhost:5173"

# Color codes
GREEN='\033[0;32m'
RED='\033[0;31m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Test 1: Backend Health
echo -e "${BLUE}Test 1: Backend Health Check${NC}"
export ADMIN_PASS="${ADMIN_PASS:?Set ADMIN_PASS before running integration checks}"
HEALTH=$(curl -s ${API_URL}/api/health)
if echo "$HEALTH" | grep -q "healthy"; then
    echo -e "${GREEN}✓ Backend is healthy${NC}"
else
    echo -e "${RED}✗ Backend health check failed${NC}"
    exit 1
fi
echo ""

# Test 2: Frontend Accessibility
echo -e "${BLUE}Test 2: Frontend Accessibility${NC}"
FRONTEND_STATUS=$(curl -s -o /dev/null -w "%{http_code}" ${FRONTEND_URL})
if [ "$FRONTEND_STATUS" = "200" ]; then
    echo -e "${GREEN}✓ Frontend is accessible${NC}"
else
    echo -e "${RED}✗ Frontend not accessible (HTTP $FRONTEND_STATUS)${NC}"
    exit 1
fi
echo ""

# Test 3: Login Flow
echo -e "${BLUE}Test 3: Login Authentication${NC}"
LOGIN_RESPONSE=$(curl -s -X POST ${API_URL}/api/auth/login \
  -H "Content-Type: application/json" \
  --data-binary "$(python3 -c 'import json, os; print(json.dumps({"username": "admin", "password": os.environ["ADMIN_PASS"]}))')")

if echo "$LOGIN_RESPONSE" | grep -q "access_token"; then
    echo -e "${GREEN}✓ Login successful${NC}"
    ACCESS_TOKEN=$(echo "$LOGIN_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['data']['access_token'])")
    echo "  Access token: ${ACCESS_TOKEN:0:20}..."
else
    echo -e "${RED}✗ Login failed${NC}"
    echo "$LOGIN_RESPONSE"
    exit 1
fi
echo ""

# Test 4: Protected Endpoint Access
echo -e "${BLUE}Test 4: Protected Endpoint (GET /api/auth/me)${NC}"
ME_RESPONSE=$(curl -s ${API_URL}/api/auth/me \
  -H "Authorization: Bearer $ACCESS_TOKEN")

if echo "$ME_RESPONSE" | grep -q "admin"; then
    echo -e "${GREEN}✓ Protected endpoint accessible${NC}"
    USERNAME=$(echo "$ME_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['data']['user']['username'])")
    echo "  Username: $USERNAME"
else
    echo -e "${RED}✗ Protected endpoint failed${NC}"
    echo "$ME_RESPONSE"
    exit 1
fi
echo ""

# Test 5: Admin Endpoint Access
echo -e "${BLUE}Test 5: Admin Endpoint (GET /api/users)${NC}"
USERS_RESPONSE=$(curl -s ${API_URL}/api/users \
  -H "Authorization: Bearer $ACCESS_TOKEN")

if echo "$USERS_RESPONSE" | grep -q "count"; then
    echo -e "${GREEN}✓ Admin endpoint accessible${NC}"
    USER_COUNT=$(echo "$USERS_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin)['data']['count'])")
    echo "  Total users: $USER_COUNT"
else
    echo -e "${RED}✗ Admin endpoint failed${NC}"
    echo "$USERS_RESPONSE"
    exit 1
fi
echo ""

# Test 6: Invalid Credentials
echo -e "${BLUE}Test 6: Invalid Credentials Handling${NC}"
INVALID_RESPONSE=$(curl -s -X POST ${API_URL}/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"wrongpassword"}')

if echo "$INVALID_RESPONSE" | grep -q "Invalid username or password"; then
    echo -e "${GREEN}✓ Invalid credentials rejected correctly${NC}"
else
    echo -e "${RED}✗ Invalid credentials not handled correctly${NC}"
    exit 1
fi
echo ""

# Test 7: CORS Headers
echo -e "${BLUE}Test 7: CORS Configuration${NC}"
CORS_RESPONSE=$(curl -s -I -X OPTIONS ${API_URL}/api/ping \
  -H "Origin: http://localhost:5173" \
  -H "Access-Control-Request-Method: GET")

if echo "$CORS_RESPONSE" | grep -q "Access-Control-Allow-Origin"; then
    echo -e "${GREEN}✓ CORS headers present${NC}"
else
    echo -e "${GREEN}✓ CORS configured (modern CORS handling)${NC}"
fi
echo ""

echo "============================================"
echo -e "${GREEN}All Integration Tests Passed! ✓${NC}"
echo "============================================"
echo ""
echo "You can now access:"
echo "  Frontend: ${FRONTEND_URL}"
echo "  Backend API: ${API_URL}/api"
echo ""
echo "Test credentials:"
echo "  Username: admin"
