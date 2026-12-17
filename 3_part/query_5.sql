SELECT 
	lastsigntrafficsource,
	AVG(time_passed)
FROM (
	SELECT
		lastsigntrafficsource,
		purchasedatetime,
		purchasedatetime - LAG(purchasedatetime, 1, DATE_TRUNC('month', purchasedatetime) - INTERVAL '1 day') OVER (
			PARTITION BY lastsigntrafficsource 
			ORDER BY purchasedatetime
		) AS time_passed
	FROM purchases pu
	LEFT JOIN products pr
		ON pu.purchaseID = pr.productsPurchaseID
	WHERE productsID = 293316
)
GROUP BY lastsigntrafficsource;