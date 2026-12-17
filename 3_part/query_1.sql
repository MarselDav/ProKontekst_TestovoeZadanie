SELECT
	lastSignTrafficSource,
	COUNT(productsID) as count
FROM purchases pu
LEFT JOIN products pr
	ON pu.purchaseID = pr.productsPurchaseID
WHERE EXTRACT(ISODOW FROM purchaseDateTime) = 1
GROUP BY lastSignTrafficSource
ORDER BY count DESC;