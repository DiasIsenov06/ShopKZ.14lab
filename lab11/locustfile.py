"""Real Locust HTTP scenarios for the isolated, loopback-only ShopKZ Lab 11.

Example (from the project directory):
  python -m locust -f lab11/locustfile.py --host http://127.0.0.1:3111 \
      --headless -u 10 -r 5 -t 80s --csv lab11/results/load10/locust

Required: node lab11/seed.cjs with SHOPKZ_DB_PATH inside lab11/runtime.
LAB11_RAW_PATH chooses per-request JSONL evidence; LAB11_PROFILE enables a
stress/spike/endurance shape. No orders, registration or password hashing are
performed by the load scenario. Login still performs the real API's bcrypt
verification and is explicitly named separately in the statistics.
"""
from __future__ import annotations

import json
import os
import random
import time
from pathlib import Path
from urllib.parse import urlsplit

import gevent
from gevent.queue import Empty, Queue
from locust import HttpUser, LoadTestShape, between, events, task
from locust.exception import StopUser

HERE = Path(__file__).resolve().parent
FIXTURE_PATH = Path(os.environ.get('LAB11_FIXTURE', HERE / 'runtime' / 'fixture.json'))
PROFILE = os.environ.get('LAB11_PROFILE', '').strip().lower()
if PROFILE not in ('', 'stress', 'spike', 'endurance'):
    raise ValueError('LAB11_PROFILE must be empty, stress, spike, or endurance')
_fixture = None
_accounts = Queue()
_raw = None
_environment = None
_started = None
_lifecycle_path = None
_random = random.Random(int(os.environ.get('LAB11_RANDOM_SEED', '1101')))


def _require_loopback(host):
    parsed = urlsplit(host or '')
    if (parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', '::1', 'localhost')
            or not parsed.port or parsed.username or parsed.password or parsed.path not in ('', '/')):
        raise ValueError('Lab 11 only permits an explicit HTTP loopback host and port.')


@events.test_start.add_listener
def start_evidence(environment, **kwargs):
    global _fixture, _raw, _environment, _started, _lifecycle_path
    _require_loopback(environment.host)
    _environment = environment
    _started = time.perf_counter()
    _lifecycle_path = Path(os.environ.get('LAB11_LIFECYCLE_PATH', HERE / 'runtime' / 'lifecycle.json'))
    _lifecycle_path.write_text(json.dumps({'start_epoch':time.time(),'event':'test_start'}),encoding='utf-8')
    stop_path = os.environ.get('LAB11_STOP_PATH')
    if stop_path:
        def watch_stop():
            while environment.runner and environment.runner.state not in ('stopped', 'cleanup'):
                if Path(stop_path).exists():
                    environment.runner.quit()
                    return
                gevent.sleep(.25)
        gevent.spawn(watch_stop)
    _fixture = json.loads(FIXTURE_PATH.read_text(encoding='utf-8'))
    runtime = (HERE / 'runtime').resolve()
    db_path = Path(_fixture['dbPath']).resolve()
    if not db_path.is_relative_to(runtime) or db_path.name.lower() == 'shopkz.db':
        raise ValueError('Fixture does not refer to an isolated lab11/runtime database.')
    if len(_fixture['accounts']) != len({a['email'] for a in _fixture['accounts']}):
        raise ValueError('Fixture contains duplicate accounts.')
    while not _accounts.empty():
        _accounts.get_nowait()
    for account in _fixture['accounts']:
        _accounts.put_nowait(account)
    raw_path = os.environ.get('LAB11_RAW_PATH')
    if raw_path:
        raw_path = Path(raw_path)
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        _raw = raw_path.open('w', encoding='utf-8', buffering=1)


@events.request.add_listener
def record_request(request_type, name, response_time, response_length, exception,
                   context=None, start_time=None, **kwargs):
    if _raw is None:
        return
    context = context or {}
    row = {
        'timestamp': time.time(),
        'start_time': start_time,
        'elapsed_s': time.perf_counter() - _started,
        'method': request_type,
        'name': name,
        'response_time_ms': response_time,
        'response_length': response_length,
        'success': exception is None,
        'error': str(exception) if exception else None,
        'users': _environment.runner.user_count if _environment.runner else 0,
        'context': context,
    }
    _raw.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')


@events.test_stop.add_listener
def close_evidence(environment, **kwargs):
    global _raw
    if _raw:
        _raw.flush()
        _raw.close()
        _raw = None
    if _lifecycle_path and _started is not None:
        _lifecycle_path.write_text(json.dumps({'start_epoch':time.time()-(time.perf_counter()-_started),'stop_epoch':time.time(),'elapsed_s':time.perf_counter()-_started,'event':'test_stop'}),encoding='utf-8')


class ShopKZUser(HttpUser):
    """Each VU has its own requests.Session, account and mutable cart."""
    wait_time = between(1.0, 2.0)
    network_timeout = 10

    def context(self):
        return {'email': getattr(self, 'email', None)}

    def _think(self):
        gevent.sleep(_random.uniform(0.3, 0.8))

    def _json(self, method, url, name, validator, *, flow, **kwargs):
        data = None
        with self.client.request(method, url, name=name, timeout=self.network_timeout,
                                 catch_response=True, context={'flow': flow}, **kwargs) as response:
            try:
                if response.status_code != 200:
                    raise ValueError(f'HTTP {response.status_code}: {response.text[:160]}')
                if 'application/json' not in response.headers.get('content-type', ''):
                    raise ValueError('Expected application/json')
                data = response.json()
                if not isinstance(data, dict) or 'error' in data:
                    raise ValueError(f'Business error or invalid JSON object: {data}')
                validator(data)
            except (ValueError, TypeError, KeyError, AssertionError) as error:
                response.failure(f'Semantic validation: {error}')
                return None
            response.success()
        return data

    def _validate_products(self, data):
        products = data['products']
        assert isinstance(products, list) and len(products) == _fixture['expectedProductCount'], 'Unexpected catalog size'
        assert all(isinstance(p, dict) and isinstance(p.get('id'), str)
                   and isinstance(p.get('name'), str) and isinstance(p.get('price'), int)
                   and p.get('price', 0) > 0 and isinstance(p.get('stock'), int)
                   and isinstance(p.get('avgRating'), (int, float))
                   for p in products), 'Invalid catalog product fields'
        assert any(p['id'] == self.product_id for p in products), 'Fixture product absent from catalog'

    def _validate_search(self, data):
        products = data['products']
        query = _fixture['search'].casefold()
        assert isinstance(products, list) and products, 'Search returned no results'
        assert all(query in p['name'].casefold() for p in products), 'Search returned unrelated product'
        assert any(p['id'] == self.product_id for p in products), 'Search missed the expected product'

    def _validate_product(self, data):
        product = data['product']
        expected = _fixture['product']
        assert product['id'] == self.product_id, 'Wrong product identity'
        assert product['name'] == expected['name'] and product['price'] == expected['price'], 'Wrong product fields'
        assert isinstance(product['stock'], int) and product['stock'] > 0, 'Expected in-stock product'
        assert isinstance(data['reviews'], list), 'Invalid reviews list'

    def _validate_empty_cart(self, data):
        assert isinstance(data['items'], list) and not data['items'], 'Own cart was not empty after deletion'

    def _validate_added_cart(self, data):
        items = data['items']
        assert isinstance(items, list) and len(items) == 1, 'Expected exactly one item in own cart'
        item = items[0]
        assert item['productId'] == self.product_id and item['qty'] == 1, 'Add/read cart operation was unsuccessful'
        assert item['price'] == _fixture['product']['price'], 'Unexpected cart price'

    def on_start(self):
        _require_loopback(self.host)
        try:
            self.account = _accounts.get_nowait()
        except Empty:
            raise RuntimeError('No unique pre-created accounts available; run seed.cjs with a larger pool.')
        self.email = self.account['email']
        self.product_id = _fixture['product']['id']

        def validate_login(data):
            user = data['user']
            assert user['email'] == self.email and user['role'] == 'customer', 'Wrong authenticated user'

        logged_in = self._json('POST', '/api/login', '01 POST /api/login [setup]', validate_login,
                               flow='setup', json=self.account)
        if logged_in is None:
            raise StopUser()
        # Reused accounts after a down-ramp must not inherit an interrupted cart task.
        self._json('DELETE', f'/api/cart/{self.product_id}', '02 DELETE /api/cart/:id [setup]',
                   self._validate_empty_cart, flow='setup')

    @task(4)
    def browse(self):
        with self.client.get('/', name='10 GET / [home]', catch_response=True,
                             context={'flow': 'browse'}, timeout=self.network_timeout) as response:
            if response.status_code != 200 or 'text/html' not in response.headers.get('content-type', '') or 'ShopKZ' not in response.text:
                response.failure('Semantic validation: expected ShopKZ HTML home page')
            else:
                response.success()
        self._think()
        self._json('GET', '/api/products', '11 GET /api/products [catalog]', self._validate_products, flow='browse')
        self._think()
        self._json('GET', '/api/products', '12 GET /api/products?search [search]', self._validate_search,
                   flow='browse', params={'search': _fixture['search']})
        self._think()
        self._json('GET', f'/api/products/{self.product_id}', '13 GET /api/products/:id [detail]',
                   self._validate_product, flow='browse')

    @task(1)
    def cart(self):
        self._json('POST', '/api/cart', '20 POST /api/cart [add]', self._validate_added_cart,
                   flow='cart', json={'productId': self.product_id, 'qty': 1})
        self._think()
        self._json('GET', '/api/cart', '21 GET /api/cart [read]', self._validate_added_cart, flow='cart')
        self._think()
        self._json('DELETE', f'/api/cart/{self.product_id}', '22 DELETE /api/cart/:id [remove]',
                   self._validate_empty_cart, flow='cart')

    def on_stop(self):
        account = getattr(self, 'account', None)
        if account:
            # Only this account is released. The next on_start cleans its cart if a
            # task was interrupted. No global process or application is terminated.
            _accounts.put_nowait(account)
            self.account = None


if PROFILE:
    class Lab11Shape(LoadTestShape):
        """Bounded profiles. Target counts are sampled every second by Locust."""
        def tick(self):
            elapsed = self.get_run_time()
            if PROFILE == 'stress':
                levels = (10, 25, 50, 75, 100)
                stage = int(elapsed // 75)
                return (levels[stage], 5) if stage < len(levels) else None
            if PROFILE == 'spike':
                if elapsed < 45:
                    return (5, 5)
                if elapsed < 105:
                    return (100, 100)
                if elapsed < 165:
                    return (5, 100)
                return None
            users = int(os.environ.get('LAB11_ENDURANCE_USERS', '25'))
            duration = int(os.environ.get('LAB11_ENDURANCE_SECONDS', '14400'))
            if not (1 <= users <= 200 and 60 <= duration <= 86400):
                raise ValueError('Endurance bounds: users 1..200; duration 60..86400 seconds')
            return (users, 5) if elapsed < duration else None
