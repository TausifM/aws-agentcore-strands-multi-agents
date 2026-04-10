import boto3

table = boto3.resource("dynamodb").Table("HolidayCalendar")

def is_holiday(date_str: str) -> bool:
    resp = table.get_item(Key={"date": date_str})
    return "Item" in resp
