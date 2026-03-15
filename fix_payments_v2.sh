#!/bin/bash

# Fix line 155 - remove updated_at completely
sed -i '155,157s/screenshot_data = $1,.*updated_at = $2/screenshot_data = $1/' webapp/routes/payments_fixed.py
sed -i '158s/WHERE id = $3/WHERE id = $2/' webapp/routes/payments_fixed.py
sed -i '158s/datetime.now(), request.payment_id/request.payment_id/' webapp/routes/payments_fixed.py

echo 'Fixed payments.py - removed updated_at references from payments table'
