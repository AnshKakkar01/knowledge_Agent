# Database Schema

## Domain: Customers / Orders / Products (E-commerce Shop)

---

## Tables

### `customers`
| Column        | Type    | Constraints         | Description                        |
|---------------|---------|---------------------|------------------------------------|
| customer_id   | INTEGER | PRIMARY KEY         | Auto-incrementing unique ID        |
| name          | TEXT    | NOT NULL            | Full name of the customer          |
| email         | TEXT    | UNIQUE NOT NULL     | Contact email                      |
| city          | TEXT    | NOT NULL            | City of residence                  |
| country       | TEXT    | NOT NULL DEFAULT 'India' | Country                       |
| created_at    | TEXT    | NOT NULL            | Account creation date (YYYY-MM-DD) |

### `products`
| Column      | Type    | Constraints  | Description                          |
|-------------|---------|--------------|--------------------------------------|
| product_id  | INTEGER | PRIMARY KEY  | Auto-incrementing unique ID          |
| name        | TEXT    | NOT NULL     | Product display name                 |
| category    | TEXT    | NOT NULL     | Category (Electronics, Footwear, …)  |
| unit_price  | REAL    | NOT NULL     | Price in INR                         |
| stock_qty   | INTEGER | NOT NULL     | Units currently in stock             |

### `orders`
| Column       | Type    | Constraints                             | Description                       |
|--------------|---------|-----------------------------------------|-----------------------------------|
| order_id     | INTEGER | PRIMARY KEY                             | Auto-incrementing unique ID       |
| customer_id  | INTEGER | NOT NULL, FK → customers(customer_id)   | Owning customer                   |
| order_date   | TEXT    | NOT NULL                                | Date placed (YYYY-MM-DD)          |
| status       | TEXT    | CHECK IN ('pending','shipped','delivered','cancelled') | Order lifecycle state |
| total_amount | REAL    | NOT NULL DEFAULT 0                      | Sum of (quantity × unit_price) for all line items |

### `order_items`
| Column     | Type    | Constraints                          | Description                          |
|------------|---------|--------------------------------------|--------------------------------------|
| item_id    | INTEGER | PRIMARY KEY                          | Auto-incrementing unique ID          |
| order_id   | INTEGER | NOT NULL, FK → orders(order_id)      | Parent order                         |
| product_id | INTEGER | NOT NULL, FK → products(product_id)  | Product being ordered                |
| quantity   | INTEGER | NOT NULL                             | Units ordered                        |
| unit_price | REAL    | NOT NULL                             | Price at time of order (snapshot)    |

---

## Relationships

```
customers  1 ──────< orders  1 ──────< order_items >────── 1  products
```

- One **customer** can place many **orders**.
- One **order** contains one or more **order_items**.
- Each **order_item** references exactly one **product**.

---

## Design Notes

**Why this schema?**

1. **Normalization (3NF):** Customer details, product catalog, and order line items are separated so there is no duplication. Updating a customer's city or a product's price touches exactly one row.

2. **unit_price snapshot on order_items:** Product prices can change over time. Storing the price at the time of purchase in `order_items.unit_price` means historical revenue calculations remain accurate even if `products.unit_price` is later updated.

3. **Denormalized `total_amount` on orders:** `orders.total_amount` is technically derivable from `SUM(order_items.quantity * order_items.unit_price)`, but storing it as a column makes common aggregate queries (top customers by spend, average order value) significantly faster and simpler — no join to `order_items` needed.

4. **TEXT dates:** SQLite has no native DATE type. Storing dates as `YYYY-MM-DD` text allows correct lexicographic comparison and works cleanly with SQLite's `date()` and `strftime()` functions.

5. **Status CHECK constraint:** Restricting `orders.status` to a fixed set of values enforces domain integrity at the database level, preventing stale or invalid states from being inserted.

---

## Seed Data Summary

| Table        | Rows (approx.) |
|--------------|----------------|
| customers    | 15             |
| products     | 15             |
| orders       | 75–120         |
| order_items  | 150–300        |
