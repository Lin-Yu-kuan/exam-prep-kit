using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;

namespace MdHtmlReaderLauncher
{
    internal static class Program
    {
        private const string EmbedPlaceholder = "<script id=\"embedded-data\" type=\"application/json\">null</script>";

        [STAThread]
        private static int Main(string[] args)
        {
            try
            {
                string appDir = AppDomain.CurrentDomain.BaseDirectory;
                string templatePath = Path.Combine(appDir, "md-reader.html");
                if (!File.Exists(templatePath))
                {
                    MessageBox.Show(
                        "找不到閱讀器模板 md-reader.html：\n" + templatePath,
                        "Markdown 閱讀器",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Error
                    );
                    return 1;
                }

                string targetToOpen = templatePath;
                if (args != null && args.Length > 0 && !string.IsNullOrWhiteSpace(args[0]))
                {
                    string mdPath = Path.GetFullPath(args[0]);
                    if (!File.Exists(mdPath))
                    {
                        MessageBox.Show(
                            "找不到指定的 Markdown 檔案：\n" + mdPath,
                            "Markdown 閱讀器",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Error
                        );
                        return 1;
                    }
                    targetToOpen = BuildTempHtml(mdPath, templatePath);
                }

                if (Environment.GetEnvironmentVariable("MDR_NO_OPEN") != "1")
                {
                    Process.Start(new ProcessStartInfo(targetToOpen) { UseShellExecute = true });
                }
                return 0;
            }
            catch (Exception ex)
            {
                MessageBox.Show(
                    "開啟 Markdown 失敗：\n" + ex.Message,
                    "Markdown 閱讀器",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
                return 1;
            }
        }

        private static string BuildTempHtml(string mdPath, string templatePath)
        {
            string template = File.ReadAllText(templatePath, Encoding.UTF8);
            if (!template.Contains(EmbedPlaceholder))
            {
                throw new InvalidOperationException("md-reader.html 缺少 embedded-data 嵌入點。");
            }

            string mdContent = File.ReadAllText(mdPath, Encoding.UTF8);
            string fileName = Path.GetFileName(mdPath);
            string payload = "{\"filename\":" + JsonEscape(fileName) + ",\"content\":" + JsonEscape(mdContent) + "}";
            payload = payload.Replace("</", "<\\/");

            string embeddedTag = "<script id=\"embedded-data\" type=\"application/json\">" + payload + "</script>";
            string resultHtml = ReplaceFirst(template, EmbedPlaceholder, embeddedTag);

            string tempDir = Path.Combine(Path.GetTempPath(), "md-html-reader");
            Directory.CreateDirectory(tempDir);

            string hash = ShortHash(mdPath);
            string safeBaseName = Path.GetFileNameWithoutExtension(mdPath);
            string outPath = Path.Combine(tempDir, safeBaseName + "_" + hash + ".html");
            File.WriteAllText(outPath, resultHtml, new UTF8Encoding(false));
            return outPath;
        }

        private static string ReplaceFirst(string text, string search, string replace)
        {
            int pos = text.IndexOf(search, StringComparison.Ordinal);
            if (pos < 0) return text;
            return text.Substring(0, pos) + replace + text.Substring(pos + search.Length);
        }

        private static string ShortHash(string input)
        {
            using (var sha = SHA256.Create())
            {
                byte[] bytes = sha.ComputeHash(Encoding.UTF8.GetBytes(input.ToLowerInvariant()));
                var sb = new StringBuilder(8);
                for (int i = 0; i < 4; i++)
                {
                    sb.Append(bytes[i].ToString("x2"));
                }
                return sb.ToString();
            }
        }

        private static string JsonEscape(string value)
        {
            var sb = new StringBuilder(value.Length + 16);
            sb.Append('"');
            foreach (char ch in value)
            {
                switch (ch)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\b': sb.Append("\\b"); break;
                    case '\f': sb.Append("\\f"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (ch < ' ')
                        {
                            sb.Append("\\u").Append(((int)ch).ToString("x4"));
                        }
                        else
                        {
                            sb.Append(ch);
                        }
                        break;
                }
            }
            sb.Append('"');
            return sb.ToString();
        }
    }
}
