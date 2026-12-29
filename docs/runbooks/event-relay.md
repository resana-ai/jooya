# Runbook: events

Jooya writes its events to `outbox_events` in the transaction of the change. The relay sends them to Kafka in order.
The consumer reads the events of Core and the other products and notes each one in `processed_events`. The numbers
behind the alerts are at `/metrics` of the API, which only the cluster's Prometheus reaches.

## A data request is open (JooyaDataRequestOpen, page)

Core asked Jooya to delete or export what it holds about a person, and it is not finished. It is tried again every
minute, and each try writes a line with `ALARM` in the log. Nobody else's events wait for it.

```sql
SELECT id, last_error, processed_at FROM processed_events WHERE open_event IS NOT NULL;
```

`last_error` names the answer of Core. 403: the product's client lost a right, or the organisation removed the
product. 404: Core does not know the request; ask Core's team before you do anything. A `KeyError` or `ValueError`:
the request is not one that this version understands, so update the product.

Repair the cause and wait a minute. Do not delete the row: the person's data would stay without anybody knowing.

## Something was set aside (JooyaEventRefused, ticket)

It was refused for good, so the rest went on without it. Look why:

```sql
-- going out: too large, or not readable
SELECT id, event_type, last_error, created_at FROM outbox_events WHERE set_aside_at IS NOT NULL;
-- coming in: the event does not have what Jooya needs
SELECT id, last_error, processed_at FROM processed_events WHERE last_error IS NOT NULL AND open_event IS NULL;
```

Send one that goes out again after its cause is repaired. Later events about the same record were already sent, so
check first that an old one does no harm:

```sql
UPDATE outbox_events SET set_aside_at = NULL, last_error = NULL WHERE id = '<id>';
```

For one that comes in: delete its row in `processed_events`, find the event by its id on the topic (the type without
its last part) and publish the same bytes again. Products that already have it skip it by its id.

```sh
rpk topic consume <topic> -o start:end -f '%v\n' | grep '<event id>' | rpk topic produce <topic> -f '%v\n'
```

When nothing needs to be done, end the alert: delete the row in `outbox_events`, or set `last_error` to NULL in
`processed_events`.

## Events wait (JooyaOutboxWaiting, page)

The oldest event has waited more than five minutes. Is the relay running (`kubectl get deploy jooya-relay`), and does
it reach Kafka? Nothing is lost: it all goes out, in order, once the way is free.

## Nobody reports (JooyaOutboxUnknown, page)

`/metrics` gives no answer. Is the API running, does it reach PostgreSQL, and does Prometheus reach it (the network
policy lets only the namespace `monitoring` in)?
