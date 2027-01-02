using Microsoft.Data.SqlClient;
using Xunit;

namespace Lab.SqlTests;

public class ConnectionTests
{
    [Fact]
    public async Task Connects_to_the_server_from_the_environment()
    {
        var connectionString = Environment.GetEnvironmentVariable("LAB_TEST_SQL");
        Assert.False(string.IsNullOrEmpty(connectionString), "LAB_TEST_SQL is not set");

        await using var connection = new SqlConnection($"{connectionString};Database=master");
        await connection.OpenAsync();
        await using var command = new SqlCommand("SELECT 1", connection);

        Assert.Equal(1, await command.ExecuteScalarAsync());
    }
}
