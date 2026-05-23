using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Markup.Xaml;

namespace AE360PrintClient;

public partial class App : Application
{
    public override void Initialize()
    {
        AvaloniaXamlLoader.Load(this);
    }

    public override void OnFrameworkInitializationCompleted()
    {
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime escritorio)
        {
            // Sin esto, al ocultar la ventana (bandeja) Avalonia puede dar por finalizada la app al no quedar ventanas “abiertas”.
            escritorio.ShutdownMode = ShutdownMode.OnExplicitShutdown;
            escritorio.MainWindow = new MainWindow();
        }

        base.OnFrameworkInitializationCompleted();
    }
}
