import pytest

from perfagent.api import azure_urls


@pytest.mark.parametrize(
    "url",
    [
        "https://dev.azure.com/sbhargav122002/AI%20Test%20setup",
        "https://dev.azure.com/sbhargav122002/AI%20Test%20setup/",
        "https://dev.azure.com/sbhargav122002/AI%20Test%20setup/_build",
        "https://dev.azure.com/sbhargav122002/AI%20Test%20setup/_build?definitionId=3",
        "https://sbhargav122002.visualstudio.com/AI%20Test%20setup/_build",
        "https://sbhargav122002.visualstudio.com/DefaultCollection/AI%20Test%20setup",
    ],
)
def test_project_urls_people_copy_are_accepted(url):
    assert azure_urls.parse_project_url(url) == ("sbhargav122002", "AI Test setup")


@pytest.mark.parametrize(
    "url",
    [
        "http://dev.azure.com/org/project",  # not https
        "https://dev.azure.com/org",  # no project
        "https://dev.azure.com/org/_settings",  # organization page, not a project
        "https://user:pw@dev.azure.com/org/project",  # credentials
        "https://evil.example/org/project",
        "https://a.b.visualstudio.com/project",
    ],
)
def test_other_urls_are_refused(url):
    assert azure_urls.parse_project_url(url) is None


def test_run_urls_match_across_spelling_and_host():
    server = "https://dev.azure.com/sbhargav122002/AI%20Test%20setup/_build/results?buildId=42"
    runner_variants = [
        "https://dev.azure.com/SBhargav122002/AI%20Test%20Setup/_build/results?buildId=42",
        "https://sbhargav122002.visualstudio.com/AI%20Test%20setup/_build/results?buildId=42",
        "https://sbhargav122002.visualstudio.com/DefaultCollection/AI%20Test%20setup/_build/results?buildId=42",
    ]
    assert all(azure_urls.run_key(url) == azure_urls.run_key(server) for url in runner_variants)
    assert azure_urls.build_id(server) == "42"
    assert azure_urls.run_key(server.replace("42", "43")) != azure_urls.run_key(server)
    assert azure_urls.run_key("https://dev.azure.com/org/project/_build") is None
