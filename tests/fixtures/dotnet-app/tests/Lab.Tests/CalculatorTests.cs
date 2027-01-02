using Xunit;

namespace Lab.Tests;

public class CalculatorTests
{
    [Fact]
    public void Adds() => Assert.Equal(5, Calculator.Add(2, 3));
}
