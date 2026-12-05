-- Milestone 3 Helper implementations
USE LocalDeliveryMarketplace_Team_44;
GO

-- Add any custom helpers below.

-- ============================================================
-- Section 3.6 (Customer: browsing, orders and feedback)
-- ============================================================

-- h_ProductCategories
-- The product categories a customer can browse by (3.6.a), with how many
-- active businesses currently sell at least one available product in each.
CREATE OR ALTER VIEW h_ProductCategories
AS
SELECT p.category,
       COUNT(DISTINCT p.business_id) AS business_count
FROM Product p
INNER JOIN Business b ON b.business_id = p.business_id
WHERE p.is_available = 1
  AND b.status = 'Active'
GROUP BY p.category;
GO

-- h_MyFavoriteBusinesses
-- The businesses a customer marked as favorite (3.6.b). My_Favorites (4.6.p)
-- only returns favorite products, so this lists the favorite businesses.
CREATE OR ALTER FUNCTION h_MyFavoriteBusinesses (@customer_id INT)
RETURNS TABLE
AS
RETURN
(
    SELECT b.business_id,
           b.name AS business_name,
           z.zone_name,
           b.status,
           CASE WHEN b.status = 'Active' THEN 1 ELSE 0 END AS is_orderable
    FROM Favorite_Business fb
    INNER JOIN Business b ON b.business_id = fb.business_id
    INNER JOIN Zone z ON z.zone_id = b.zone_id
    WHERE fb.customer_id = @customer_id
);
GO

-- ============================================================
-- Period pickers (admin, partner and rider reports)
-- ============================================================

-- h_FirstOrderDay
-- The day of the platform's first order: where the "All time" period starts.
CREATE OR ALTER VIEW h_FirstOrderDay
AS
SELECT CAST(MIN(o.order_date) AS DATE) AS first_day
FROM Orders o;
GO

-- h_LastOrderDay
-- The latest day with an order that has a part not cancelled, which is a day
-- Daily_Revenue_Report has sales for: "Revenue of a day" opens on it.
CREATE OR ALTER VIEW h_LastOrderDay
AS
SELECT CAST(MAX(o.order_date) AS DATE) AS last_day
FROM Orders o
WHERE EXISTS (SELECT 1 FROM SubOrder s
              WHERE s.order_id = o.order_id AND s.status <> 'Cancelled');
GO

-- ============================================================
-- Photos (all pages). The database stores no pictures, so the
-- website picks a photo by rules from these facts (see media.py).
-- ============================================================

-- h_BusinessPictureKeys
-- For each business: its name, type, cuisine and food category, and the
-- category most of its products are in (ties go to the first alphabetically).
CREATE OR ALTER VIEW h_BusinessPictureKeys
AS
SELECT b.business_id,
       b.name AS business_name,
       CASE WHEN ph.business_id IS NOT NULL THEN 'Pharmacy'
            WHEN r.business_id IS NOT NULL THEN 'Restaurant' END AS business_type,
       r.cuisine_type,
       r.food_category,
       (SELECT TOP 1 p.category
        FROM Product p
        WHERE p.business_id = b.business_id
        GROUP BY p.category
        ORDER BY COUNT(*) DESC, p.category) AS main_category
FROM Business b
LEFT JOIN Restaurant r ON r.business_id = b.business_id
LEFT JOIN Pharmacy ph ON ph.business_id = b.business_id;
GO

-- h_ProductPictureKeys
-- For each product: its name and category.
CREATE OR ALTER VIEW h_ProductPictureKeys
AS
SELECT p.product_id,
       p.name AS product_name,
       p.category
FROM Product p;
GO
