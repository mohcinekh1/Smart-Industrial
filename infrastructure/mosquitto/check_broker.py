"""Teste le broker local avec des messages synthétiques de transport seulement."""
from pathlib import Path
import json
import subprocess
import time

cfg = json.loads((Path(__file__).resolve().parent / '.local/connection.json').read_text(encoding='utf-8'))
container = 'siip-mqtt-test-broker-1'
topic = cfg['topic']


def command(client, user=None, password=None):
    result = ['docker', 'exec', container, client, '-h', '127.0.0.1', '-p', '1883']
    if user is not None:
        result += ['-u', user, '-P', password]
    return result


def subscribe(user, password):
    return subprocess.Popen(command('mosquitto_sub', user, password) + ['-q', '1', '-t', topic, '-C', '1', '-W', '3'],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def publish(user, password, value):
    return subprocess.run(command('mosquitto_pub', user, password) + ['-q', '1', '-t', topic, '-m', value],
                          capture_output=True, text=True, timeout=8)


def main():
    unauthenticated = subprocess.run(command('mosquitto_sub') + ['-t', topic, '-C', '1', '-W', '2'], capture_output=True, text=True, timeout=8)
    if unauthenticated.returncode == 0:
        raise AssertionError('Connexion anonyme acceptée')

    good = subscribe(cfg['consumer_user'], cfg['consumer_password'])
    time.sleep(0.8)
    sent = publish(cfg['producer_user'], cfg['producer_password'], 'TRANSPORT_TEST_ONLY')
    output, _ = good.communicate(timeout=8)
    if sent.returncode != 0 or good.returncode != 0 or output.strip() != 'TRANSPORT_TEST_ONLY':
        raise AssertionError('Message autorisé non reçu')

    allowed = subscribe(cfg['consumer_user'], cfg['consumer_password'])
    time.sleep(0.8)
    publish(cfg['outsider_user'], cfg['outsider_password'], 'FORBIDDEN_TEST')
    output, _ = allowed.communicate(timeout=8)
    if output.strip() or allowed.returncode == 0:
        raise AssertionError('Publication interdite livrée')

    denied = subscribe(cfg['outsider_user'], cfg['outsider_password'])
    time.sleep(0.8)
    publish(cfg['producer_user'], cfg['producer_password'], 'PRIVATE_TEST')
    output, _ = denied.communicate(timeout=8)
    if output.strip() or denied.returncode == 0:
        raise AssertionError('Abonnement interdit livré')
    print(json.dumps({'anonymous': 'REFUSED', 'allowed_publish_subscribe_qos1': 'PASSED',
                      'unauthorized_publish': 'NOT_DELIVERED', 'unauthorized_subscription': 'NOT_DELIVERED',
                      'scope': 'synthetic local transport test, not telemetry'}, indent=2))


if __name__ == '__main__':
    main()
