SELECT *
FROM (
	SELECT DISTINCT ON (productsID)
		productsID,
		purchasedatetime,
		purchaseID
	FROM purchases pu
	LEFT JOIN products pr
		ON pu.purchaseID = pr.productsPurchaseID
	ORDER BY productsID, purchasedatetime DESC
)
ORDER BY purchasedatetime ASC, productsID ASC
LIMIT 5;