# Run it on Google Cloud

## 1. Load the data, build the tables and train the model

This part fits the free [BigQuery sandbox](https://docs.cloud.google.com/bigquery/docs/sandbox), so it needs no card and no billing account.

1. Create a project at [console.cloud.google.com/projectcreate](https://console.cloud.google.com/projectcreate). Do not link billing. Copy the project ID.
2. Open [Cloud Shell](https://shell.cloud.google.com).
3. Paste this with your own project ID:

```bash
git clone https://github.com/sakship4912/retail-analytics-bigquery
cd retail-analytics-bigquery
bash run_all.sh YOUR_PROJECT_ID
```

It stops with a message if any check fails. When it ends, your numbers are in `results/` and the model for the API is `api/model.json`. Commit both.

Things to know:

- The sandbox deletes every table and model 60 days after it was made. Run the script again to bring them back.
- It gives you 10 GiB of storage in total and 1 TiB of queries a month.
- The boosted tree is trained on Vertex AI and may ask for billing. The script carries on without it.

## 2. Put the API online

The API is one Docker container and needs no Google access.

**Render's free plan:** open [this link](https://render.com/deploy?repo=https://github.com/sakship4912/retail-analytics-bigquery), sign in and choose Apply. The settings come from `render.yaml`.

**Cloud Run, needs an active billing account:**

```bash
gcloud run deploy return-buyer --source . --region asia-south1 --allow-unauthenticated --max-instances 1
```

Open the link it gives you. The page lets you score a test visitor.

## 3. Make the charts

In [Looker Studio](https://lookerstudio.google.com), add BigQuery as a data source and pick `shop.agg_daily_channel`.

- **Conversion rate by channel:** a bar chart by `channel`, with a new field `SUM(converting_visits) / SUM(visits)`.
- **Revenue over time:** a line chart by `visit_date`, with `SUM(revenue)`.
