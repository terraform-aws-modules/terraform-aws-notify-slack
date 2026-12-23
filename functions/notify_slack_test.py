# -*- coding: utf-8 -*-
"""
    Slack Notification Test
    -----------------------

    Unit tests for `notify_slack.py`

"""

import ast
import os

import notify_slack
import pytest


def test_sns_get_slack_message_payload_snapshots(snapshot, monkeypatch):
    """
    Compare outputs of get_slack_message_payload() with snapshots stored

    Run `pipenv run test:updatesnapshots` to update snapshot images
    """

    monkeypatch.setenv("SLACK_CHANNEL", "slack_testing_sandbox")
    monkeypatch.setenv("SLACK_USERNAME", "notify_slack_test")
    monkeypatch.setenv("SLACK_EMOJI", ":aws:")

    # These are SNS messages that invoke the lambda handler; the event payload is in the
    # `message` field
    _dir = "./messages"
    messages = [f for f in os.listdir(_dir) if os.path.isfile(os.path.join(_dir, f))]

    for file in messages:
        with open(os.path.join(_dir, file), "r") as ofile:
            event = ast.literal_eval(ofile.read())

            attachments = []
            # These are as delivered wrapped in an SNS message payload so we unpack
            for record in event["Records"]:
                sns = record["Sns"]
                subject = sns["Subject"]
                message = sns["Message"]
                region = sns["TopicArn"].split(":")[3]

                attachment = notify_slack.get_slack_message_payload(
                    message=message,
                    region=region,
                    subject=subject,
                    message_attributes=sns.get("MessageAttributes"),
                )
                attachments.append(attachment)

            filename = os.path.basename(file)
            snapshot.assert_match(attachments, f"message_{filename}")


def test_event_get_slack_message_payload_snapshots(snapshot, monkeypatch):
    """
    Compare outputs of get_slack_message_payload() with snapshots stored

    Run `pipenv run test:updatesnapshots` to update snapshot images
    """

    monkeypatch.setenv("SLACK_CHANNEL", "slack_testing_sandbox")
    monkeypatch.setenv("SLACK_USERNAME", "notify_slack_test")
    monkeypatch.setenv("SLACK_EMOJI", ":aws:")

    # These are just the raw events that will be converted to JSON string and
    # sent via SNS message
    _dir = "./events"
    events = [f for f in os.listdir(_dir) if os.path.isfile(os.path.join(_dir, f))]

    for file in events:
        with open(os.path.join(_dir, file), "r") as ofile:
            event = ast.literal_eval(ofile.read())

            attachment = notify_slack.get_slack_message_payload(
                message=event, region="us-east-1", subject="bar"
            )
            attachments = [attachment]

            filename = os.path.basename(file)
            snapshot.assert_match(attachments, f"event_{filename}")


def test_environment_variables_set(monkeypatch):
    """
    Should pass since environment variables are provided
    """

    monkeypatch.setenv("SLACK_CHANNEL", "slack_testing_sandbox")
    monkeypatch.setenv("SLACK_USERNAME", "notify_slack_test")
    monkeypatch.setenv("SLACK_EMOJI", ":aws:")
    monkeypatch.setenv(
        "SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/YOUR/WEBOOK/URL"
    )

    with open(os.path.join("./messages/text_message.json"), "r") as efile:
        event = ast.literal_eval(efile.read())

        for record in event["Records"]:
            sns = record["Sns"]
            subject = sns["Subject"]
            message = sns["Message"]
            region = sns["TopicArn"].split(":")[3]

            notify_slack.get_slack_message_payload(
                message=message, region=region, subject=subject
            )


def test_environment_variables_missing():
    """
    Should pass since environment variables are NOT provided and
    will raise a `KeyError`
    """
    with pytest.raises(KeyError):
        # will raise before parsing/validation
        notify_slack.get_slack_message_payload(message={}, region="foo", subject="bar")


@pytest.mark.parametrize(
    "state,expected",
    [
        ("COMPLETED", "good"),
        ("PARTIAL", "warning"),
        ("ABORTED", "danger"),
        ("FAILED", "danger"),
        ("EXPIRED", "danger"),
        ("CREATED", None),
        ("RUNNING", None),
    ],
)
def test_format_aws_backup_job_state(state, expected):
    """
    A job state without a color should still give a message
    """
    attachment = notify_slack.format_aws_backup(
        message="An AWS Backup job changed. BackupJob ID : 1b2345b2",
        message_attributes={"State": {"Type": "String", "Value": state}},
    )

    assert attachment.get("color") == expected
    assert {"value": "`1b2345b2`", "short": False} in attachment["fields"]


@pytest.mark.parametrize(
    "region,service,expected",
    [
        (
            "us-east-1",
            "cloudwatch",
            "https://console.aws.amazon.com/cloudwatch/home?region=us-east-1",
        ),
        (
            "us-gov-east-1",
            "cloudwatch",
            "https://console.amazonaws-us-gov.com/cloudwatch/home?region=us-gov-east-1",
        ),
        (
            "us-east-1",
            "guardduty",
            "https://console.aws.amazon.com/guardduty/home?region=us-east-1",
        ),
        (
            "us-gov-east-1",
            "guardduty",
            "https://console.amazonaws-us-gov.com/guardduty/home?region=us-gov-east-1",
        ),
    ],
)
def test_get_service_url(region, service, expected):
    assert notify_slack.get_service_url(region=region, service=service) == expected


def test_get_service_url_exception():
    """
    Should raise error since service is not defined in enum
    """
    with pytest.raises(KeyError):
        notify_slack.get_service_url(region="us-east-1", service="athena")


def test_format_cloudwatch_alarm_replaces_backticks_in_code_spans():
    """
    Should replace backticks inside code-span fields with single quotes so
    Slack's code formatting does not break and the quoting is kept.
    """
    alarm = {
        "AlarmName": "`Backtick` alarm",
        "AlarmDescription": "App is reporting `A JPA error` and `another`",
        "AWSAccountId": "000000000000",
        "NewStateValue": "ALARM",
        "NewStateReason": "Threshold `5` crossed",
        "StateChangeTime": "2017-01-12T16:30:42.236+0000",
        "Region": "US (Virginia)",
        "OldStateValue": "OK",
    }

    attachment = notify_slack.format_cloudwatch_alarm(alarm, region="us-east-1")
    fields = {field["title"]: field["value"] for field in attachment["fields"]}

    assert fields["Alarm Name"] == "`'Backtick' alarm`"
    assert fields["Alarm Description"] == "`App is reporting 'A JPA error' and 'another'`"
    assert fields["Alarm reason"] == "`Threshold '5' crossed`"
